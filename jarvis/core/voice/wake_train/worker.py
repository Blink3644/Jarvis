"""Trains a custom wake word on this PC. Runs inside the training kit's own Python (see kit.py), never inside
Jarvis itself, and imports nothing from Jarvis.

It follows openWakeWord's own training recipe (openwakeword/train.py and its automatic_model_training notebook,
v0.6.0, Apache-2.0), with two changes so it runs on Windows:
- speech is made by piper-sample-generator v2.0.0 with a small stand-in for piper-phonemize (which has no
  Windows build): the same espeak-ng phonemes, from piper-tts's Windows build (kit/piper_phonemize.py);
- the voice file is loaded with torch's safe loader, allowing only the classes it is made of, after its
  checksum is checked.
It also adds the user's own recordings to the wake-phrase examples, and "Hey <name>" near-misses.

Progress goes to stdout as one JSON object per line: {"stage", "done", "total", "msg"}; the last line is
{"stage": "finished", "model": path, "report": {...}} or {"stage": "failed", "msg": ...}.
Every stage skips work that's already done, so a stopped run carries on where it left off.

usage: python worker.py --phrase "hey computer" --work DIR --assets DIR [--my-voice DIR] [--quick]
"""
import argparse
import hashlib
import json
import logging
import os
import random
import shutil
import sys
import time
import urllib.request
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent

PT_URL = "https://github.com/rhasspy/piper-sample-generator/releases/download/v2.0.0/en_US-libritts_r-medium.pt"
PT_SHA256 = "e95ee53770bf598c354a6e6dbfc95ccb259aeeb501d35a86be8a767429ab0ff6"
PSG_ZIP = "https://github.com/rhasspy/piper-sample-generator/archive/refs/tags/v2.0.0.zip"
HF = "https://huggingface.co/datasets"
ACAV_URL = f"{HF}/davidscripka/openwakeword_features/resolve/main/openwakeword_features_ACAV100M_2000_hrs_16bit.npy"
VAL_URL = f"{HF}/davidscripka/openwakeword_features/resolve/main/validation_set_features.npy"
AUDIOSET_URL = f"{HF}/agkphysics/AudioSet/resolve/main/data/bal_train09.tar"
RIR_REPO = "davidscripka/MIT_environmental_impulse_responses"

# "Hey <name>": the near-misses that woke Jarvis in tests ("Hey Charles", "Hey Travis")
NAMES = ("Adam Alex Andrew Anna Ben Carl Carter Casey Charles Charlie Chris Colin Connor Danny David Derek Dylan "
         "Emma Eric Ethan Frank George Grace Harry Hunter Jack Jake James Jamie Jason Jerry Jim John Jordan Josh "
         "Kevin Kyle Leo Liam Lucas Luke Marcus Mark Martin Max Mike Nathan Nick Noah Oliver Oscar Owen Paul Ryan "
         "Sam Sarah Scott Simon Steve Tom Tony Travis Tyler Victor Will").split()


def say(stage, done=0, total=0, msg=""):
    print(json.dumps({"stage": stage, "done": done, "total": total, "msg": msg}), flush=True)


# ---------------------------------------------------------------- downloads
def download(url, dest: Path, stage, sha256=None):
    """Resumable download (keeps a .part file), then optional checksum."""
    if dest.exists():
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    have = part.stat().st_size if part.exists() else 0
    req = urllib.request.Request(url, headers={"User-Agent": "Jarvis-wake-trainer",
                                               **({"Range": f"bytes={have}-"} if have else {})})
    with urllib.request.urlopen(req, timeout=60) as r:
        if have and r.status != 206:          # server ignored the range: start again
            have = 0
            part.unlink(missing_ok=True)
        total = have + int(r.headers.get("Content-Length") or 0)
        with open(part, "ab") as f:
            last = 0.0
            while True:
                chunk = r.read(1 << 20)
                if not chunk:
                    break
                f.write(chunk)
                have += len(chunk)
                if time.monotonic() - last > 1:
                    last = time.monotonic()
                    say(stage, have, total, dest.name)
    if sha256 and file_sha256(part) != sha256:
        part.unlink(missing_ok=True)
        raise RuntimeError(f"{dest.name} didn't match its checksum")
    part.replace(dest)
    return dest


def file_sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def get_assets(assets: Path, quick: bool):
    """Everything the recipe needs, downloaded once and shared by every wake word made later."""
    import zipfile
    psg = assets / "piper-sample-generator-2.0.0"
    if not (psg / "generate_samples.py").exists():
        z = download(PSG_ZIP, assets / "psg.zip", "download")
        with zipfile.ZipFile(z) as zf:
            zf.extractall(assets)
        z.unlink()
    pt = download(PT_URL, psg / "models" / "en_US-libritts_r-medium.pt", "download", PT_SHA256)
    import openwakeword.utils
    openwakeword.utils.download_models(model_names=["hey_jarvis"])    # also fetches the feature models
    rirs = get_rirs(assets, psg)
    background = get_background(assets, quick)
    acav = assets / "openwakeword_features_ACAV100M_2000_hrs_16bit.npy"
    val = assets / "validation_set_features.npy"
    if not quick:
        download(VAL_URL, val, "download")
        download(ACAV_URL, acav, "download")
    return {"psg": psg, "pt": pt, "rirs": rirs, "background": background, "acav": acav, "val": val}


def get_rirs(assets: Path, psg: Path):
    """MIT room echoes (as openWakeWord's notebook uses); the few that come with piper-sample-generator if
    those can't be fetched."""
    out = assets / "mit_rirs"
    if out.exists() and any(out.glob("*.wav")):
        return out
    try:
        import io
        import numpy as np
        import soundfile as sf
        from huggingface_hub import HfApi, hf_hub_download
        files = [f for f in HfApi().list_repo_files(RIR_REPO, repo_type="dataset")
                 if f.endswith((".wav", ".parquet"))]
        out.mkdir(parents=True, exist_ok=True)
        for i, f in enumerate(files):
            say("download", i, len(files), "room echoes")
            p = hf_hub_download(RIR_REPO, f, repo_type="dataset", cache_dir=str(assets / "hf"))
            if f.endswith(".wav"):
                a, sr = sf.read(p, dtype="float32")
                write16k(out / Path(f).name, a, sr)
            else:
                import pyarrow.parquet as pq
                for j, row in enumerate(pq.read_table(p).to_pylist()):
                    au = row.get("audio") or {}
                    if au.get("bytes"):
                        a, sr = sf.read(io.BytesIO(au["bytes"]), dtype="float32")
                        write16k(out / f"{Path(f).stem}_{j}.wav", a, sr)
        if any(out.glob("*.wav")):
            return out
    except Exception as e:
        logging.warning("MIT room echoes unavailable (%s); using piper-sample-generator's", e)
    import soundfile as sf
    alt = assets / "piper_rirs"                # those are stereo 44.1 kHz; the mixer needs mono 16 kHz
    alt.mkdir(parents=True, exist_ok=True)
    for f in Path(psg / "impulses").glob("*.wav"):
        if not (alt / f.name).exists():
            a, sr = sf.read(str(f), dtype="float32")
            write16k(alt / f.name, a, sr)
    return alt


def write16k(path: Path, a, sr):
    import numpy as np
    import soundfile as sf
    from scipy.signal import resample_poly
    if a.ndim > 1:
        a = a.mean(axis=1)
    if sr != 16000:
        a = resample_poly(a, 16000, sr)
    sf.write(str(path), np.clip(a, -1, 1), 16000, subtype="PCM_16")


def get_background(assets: Path, quick: bool):
    """Background sound to mix in: one AudioSet part (as the notebook uses), plus made-up noise."""
    import numpy as np
    out = assets / "background"
    out.mkdir(parents=True, exist_ok=True)
    noise = out / "noise"
    if not noise.exists():
        noise.mkdir()
        rng = np.random.default_rng(0)
        for i in range(20):
            x = rng.normal(0, 1, 16000 * 10)
            if i % 2:
                x = np.cumsum(x)
                x -= np.convolve(x, np.ones(400) / 400, "same")
            write16k(noise / f"noise{i}.wav", 0.3 * x / np.abs(x).max(), 16000)
    aset = out / "audioset"
    if not quick and not (aset.exists() and any(aset.glob("*.wav"))):
        import tarfile
        import soundfile as sf
        tar = download(AUDIOSET_URL, assets / "bal_train09.tar", "download")
        aset.mkdir(exist_ok=True)
        with tarfile.open(tar) as tf:
            members = [m for m in tf.getmembers() if m.name.endswith(".flac")]
            for i, m in enumerate(members):
                if i % 50 == 0:
                    say("download", i, len(members), "background sounds")
                try:
                    a, sr = sf.read(tf.extractfile(m), dtype="float32")
                    write16k(aset / (Path(m.name).stem + ".wav"), a, sr)
                except Exception:
                    continue
        tar.unlink()
    return out


# ---------------------------------------------------------------- speech
def generate(text, n, out: Path, a, stage, **kw):
    """Synthetic speech with piper-sample-generator (many voices mixed), skipping what's already there."""
    import torch
    out.mkdir(parents=True, exist_ok=True)
    have = len(list(out.glob("*.wav")))
    if have >= 0.95 * n:
        return
    sys.path.insert(0, str(HERE))              # piper_phonemize stand-in
    sys.path.insert(0, str(a["psg"]))
    from generate_samples import generate_samples
    import safe_load
    say(stage, have, n)
    with torch.serialization.safe_globals(safe_load.allowed_globals()):
        generate_samples(text=text, max_samples=n - have, output_dir=str(out), model=str(a["pt"]),
                         auto_reduce_batch_size=True,
                         file_names=[uuid.uuid4().hex + ".wav" for _ in range(n)], **kw)
    say(stage, n, n)


def make_speech(phrase, work: Path, a, n, n_val, extra_negatives):
    from openwakeword.data import generate_adversarial_texts
    common = dict(noise_scales=[0.98], noise_scale_ws=[0.98], length_scales=[0.75, 1.0, 1.25])
    generate([phrase], n, work / "positive_train", a, "voices", batch_size=50, **common)
    generate([phrase], n_val, work / "positive_test", a, "voices", batch_size=50,
             noise_scales=[1.0], noise_scale_ws=[1.0], length_scales=[0.75, 1.0, 1.25])
    near = list(extra_negatives) + generate_adversarial_texts(input_text=phrase, N=n, include_partial_phrase=1.0,
                                                              include_input_words=0.2)
    random.shuffle(near)
    generate(near, n, work / "negative_train", a, "near_misses", batch_size=7, **common)
    near_val = list(extra_negatives) + generate_adversarial_texts(input_text=phrase, N=n_val,
                                                                  include_partial_phrase=1.0, include_input_words=0.2)
    generate(near_val, n_val, work / "negative_test", a, "near_misses", batch_size=7,
             noise_scales=[1.0], noise_scale_ws=[1.0], length_scales=[0.75, 1.0, 1.25])


def near_miss_phrases(phrase):
    """'Hey <name>' for phrases that start with a greeting; the phrase's last word in ordinary sentences."""
    words = phrase.lower().split()
    out = []
    if words and words[0] in ("hey", "hi", "ok", "okay", "yo"):
        out += [f"{words[0]} {n}" for n in NAMES if n.lower() not in words]
    last = words[-1] if words else ""
    if last:
        out += [f"the {last} is over there", f"where is my {last}", f"I think the {last} is broken"]
    return out


def add_my_voice(my_voice: Path | None, work: Path, rounds=10):
    """The user's own recordings go into the wake-phrase examples many times (each copy is augmented
    differently), and a few are kept back to test the finished model."""
    if not my_voice or not my_voice.exists():
        return []
    clips = sorted(my_voice.glob("*.wav"))
    if not clips:
        return []
    keep = clips[::5]                          # every 5th one is only used for the final test
    dest = work / "positive_train"
    for c in clips:
        if c in keep:
            continue
        for r in range(rounds):
            target = dest / f"me_{c.stem}_{r}.wav"
            if not target.exists():
                shutil.copy(c, target)
    return keep


# ---------------------------------------------------------------- features and training
def clip_length(work: Path):
    import numpy as np
    import scipy.io.wavfile
    clips = list((work / "positive_test").glob("*.wav"))
    lens = [len(scipy.io.wavfile.read(str(random.choice(clips)))[1]) for _ in range(50)]
    total = int(round(np.median(lens) / 1000) * 1000) + 12000
    return 32000 if total < 32000 or abs(total - 32000) <= 4000 else total


def make_features(work: Path, a, total_length, rounds=1, batch=16):
    import torch
    from openwakeword.data import augment_clips
    from openwakeword.utils import compute_features_from_generator
    rirs = [str(p) for p in Path(a["rirs"]).glob("*.wav")]
    bg = [str(p) for p in Path(a["background"]).rglob("*.wav")]
    ncpu = max(1, (os.cpu_count() or 2) // 2)
    for i, name in enumerate(("positive_train", "negative_train", "positive_test", "negative_test")):
        out = work / f"{name.replace('_', '_features_')}.npy"
        if out.exists():
            continue
        clips = [str(p) for p in (work / name).glob("*.wav")] * rounds
        say("features", i, 4, name)
        gen = augment_clips(clips, total_length=total_length, batch_size=batch,
                            background_clip_paths=bg, RIR_paths=rirs)
        tmp = out.with_name(out.stem + ".part.npy")
        compute_features_from_generator(gen, n_total=len(clips), clip_duration=total_length,
                                        output_file=str(tmp), device="cpu", ncpu=ncpu)
        tmp.replace(out)
    torch.cuda.empty_cache() if torch.cuda.is_available() else None


def report_training_steps(total):
    """openWakeWord shows training progress with tqdm only; pass its "Training" loops on as progress lines."""
    import openwakeword.train as t
    plain, done = t.tqdm, [0]

    def counted(it, *a, **k):
        if k.get("desc") != "Training":
            return plain(it, *a, **k)

        def gen():
            for x in it:
                done[0] += 1
                if done[0] % max(1, total // 100) == 0:
                    say("training", min(done[0], total), total)
                yield x
        return gen()
    t.tqdm = counted


def train(work: Path, a, total_length, name, steps, quick):
    """openWakeWord's train.py --train_model, step for step (without the TensorFlow Lite copy we don't use)."""
    import numpy as np
    import torch
    import openwakeword.utils
    from openwakeword.data import mmap_batch_generator
    from openwakeword.train import Model

    F = openwakeword.utils.AudioFeatures(device="cpu")
    input_shape = F.get_embedding_shape(total_length // 16000)
    oww = Model(n_classes=1, input_shape=input_shape, model_type="dnn", layer_dim=32,
                seconds_per_example=1280 * input_shape[0] / 16000)

    def f(x, n=16):
        if n > x.shape[1] or n < x.shape[1]:
            x = np.vstack(x)
            return np.array([x[i:i + n, :] for i in range(0, x.shape[0] - n, n)])
        return x

    files = {"ACAV100M_sample": str(a["acav"])}
    n_per = {"ACAV100M_sample": 1024, "adversarial_negative": 50, "positive": 50}
    data_tf = {k: f for k in files}
    files["positive"] = str(work / "positive_features_train.npy")
    files["adversarial_negative"] = str(work / "negative_features_train.npy")
    label_tf = {k: (lambda x: [1 for _ in x]) if k == "positive" else (lambda x: [0 for _ in x]) for k in files}
    gen = mmap_batch_generator(files, n_per_class=n_per, data_transform_funcs=data_tf, label_transform_funcs=label_tf)

    class IterDataset(torch.utils.data.IterableDataset):
        def __init__(self, g):
            self.g = g

        def __iter__(self):
            return self.g

    # Windows starts worker processes from scratch; one in-process loader is simpler and fast enough here
    X_train = torch.utils.data.DataLoader(IterDataset(gen), batch_size=None, num_workers=0)
    fp = np.load(str(a["val"])).astype(np.float32)
    fp = np.array([fp[i:i + input_shape[0]] for i in range(0, fp.shape[0] - input_shape[0], 1)])
    X_val_fp = torch.utils.data.DataLoader(
        torch.utils.data.TensorDataset(torch.from_numpy(fp), torch.from_numpy(np.zeros(len(fp), np.float32))),
        batch_size=len(fp))
    pos = np.load(str(work / "positive_features_test.npy")).astype(np.float32)
    neg = np.load(str(work / "negative_features_test.npy")).astype(np.float32)
    labels = np.hstack((np.ones(len(pos)), np.zeros(len(neg)))).astype(np.float32)
    X_val = torch.utils.data.DataLoader(
        torch.utils.data.TensorDataset(torch.from_numpy(np.vstack((pos, neg))), torch.from_numpy(labels)),
        batch_size=len(labels))

    say("training", 0, steps, "graphics card" if torch.cuda.is_available() else "processor")
    report_training_steps(int(steps * 1.11))        # auto_train runs steps, then steps/10, then steps/100
    best = oww.auto_train(X_train=X_train, X_val=X_val, false_positive_val_data=X_val_fp, steps=steps,
                          max_negative_weight=1500, target_fp_per_hour=0.2)
    oww.export_model(model=best, model_name=name, output_dir=str(work))
    return work / f"{name}.onnx", {"val_recall": float(getattr(oww, "best_val_recall", 0) or 0),
                                   "val_fp_per_hour": float(getattr(oww, "best_val_fp", 0) or 0)}


def test_model(model: Path, clips, need=0.5, frames=2):
    """How many held-back clips (the user's own, if any) wake the finished model, judged like Jarvis does."""
    import numpy as np
    import soundfile as sf
    from openwakeword.model import Model
    if not clips:
        return None
    m = Model(wakeword_models=[str(model)], inference_framework="onnx")
    hits = 0
    for c in clips:
        a, sr = sf.read(str(c), dtype="int16")
        a = np.concatenate([np.zeros(16000, np.int16), a, np.zeros(16000, np.int16)])
        m.reset()
        run = best = 0
        for i in range(0, len(a) - 1279, 1280):
            s = list(m.predict(a[i:i + 1280]).values())[0]
            run = run + 1 if s >= need else 0
            best = max(best, run)
        hits += best >= frames
    return {"heard": hits, "of": len(clips)}


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--phrase", required=True)
    p.add_argument("--work", required=True)
    p.add_argument("--assets", required=True)
    p.add_argument("--my-voice")
    p.add_argument("--samples", type=int, default=10000)
    p.add_argument("--steps", type=int, default=50000)
    p.add_argument("--quick", action="store_true", help="tiny run for testing the steps (no big downloads)")
    p.add_argument("--acav", help="(testing) use this features file instead of downloading ACAV100M")
    p.add_argument("--val", help="(testing) use this validation features file")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", stream=sys.stderr)
    phrase = " ".join(args.phrase.lower().split())
    name = "_".join(w for w in phrase.replace("'", "").split() if w.isalnum()) or "wake_word"
    work, assets = Path(args.work), Path(args.assets)
    work.mkdir(parents=True, exist_ok=True)
    random.seed(0)
    t0 = time.monotonic()
    try:
        a = get_assets(assets, args.quick)
        if args.acav:
            a["acav"] = Path(args.acav)
        if args.val:
            a["val"] = Path(args.val)
        n, n_val = args.samples, max(200, args.samples // 5)
        make_speech(phrase, work, a, n, n_val, near_miss_phrases(phrase))
        held_back = add_my_voice(Path(args.my_voice) if args.my_voice else None, work)
        total = clip_length(work)
        make_features(work, a, total)
        model, report = train(work, a, total, name, args.steps, args.quick)
        report["my_voice"] = test_model(model, held_back)
        report["minutes"] = round((time.monotonic() - t0) / 60, 1)
        print(json.dumps({"stage": "finished", "model": str(model), "report": report}), flush=True)
        return 0
    except Exception as e:
        logging.exception("training failed")
        print(json.dumps({"stage": "failed", "msg": f"{type(e).__name__}: {e}"}), flush=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())
