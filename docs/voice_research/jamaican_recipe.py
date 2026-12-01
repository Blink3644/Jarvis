"""Rebuild the Jamaican voice the owner picked on 2026-11-30 ("version 3, steadier source").

Research script only, NOT part of Jarvis (needs PyTorch). Run on Linux or Windows in its own venv:
    pip install torch --index-url https://download.pytorch.org/whl/cpu
    pip install transformers scipy librosa chatterbox-tts "setuptools<81"
and the `rubberband` command-line tool (apt install rubberband-cli / rubberband.cc for Windows).

    python jamaican_recipe.py OUT_DIR "line one" "line two" ...

Lines are Jamaican Creole in the phonetic spelling Meta's model was trained on: lowercase a-z, spaces,
' and - only (no digits or punctuation). See NOTES.md "Jamaican voice research" for the spelling style.
Words the model garbles have tested spellings in RESPELL in jarvis/core/voice/jamaican.py (tuned by ear
2026-12-01); live Jarvis uses only step 1 below, as ONNX.

Pipeline:
  1. Meta MMS Jamaican (facebook/mms-tts-jam, CC-BY-NC-4.0) speaks the lines, with less random wobble
     (noise_scale 0.4, noise_scale_duration 0.5; model defaults are 0.667 / 0.8).
  2. A short "voice sample" is made once: MMS says one sentence with default settings, then Rubber Band
     lowers it 2 semitones (formants move too, which gives the "bigger" sound).
  3. Chatterbox voice conversion (ResembleAI/chatterbox, MIT) re-voices step 1 as the step-2 voice:
     24 kHz, much less robotic than pitch-shifting the speech itself. Chatterbox's Perth watermark stays on.
"""
import subprocess
import sys
from pathlib import Path

import librosa
import numpy as np
import scipy.io.wavfile as wavfile
import torch
from chatterbox.models.s3tokenizer import S3_SR
from chatterbox.vc import ChatterboxVC
from transformers import AutoTokenizer, VitsModel

SAMPLE_TEXT = "gud iivnin sa di wedda nais an sonni tide an yu taima set fi ten minit"
PAUSE_S = 0.35          # silence between lines
SHIFT_SEMITONES = -2    # "bigger" voice sample
STEADY = (0.4, 0.5)     # (noise_scale, noise_scale_duration) for the spoken lines
CFM_STEPS = 10          # Chatterbox default; 25 was not clearly better and twice as slow


def mms_speak(model, tok, lines, noise, seed0=0) -> np.ndarray:
    model.noise_scale, model.noise_scale_duration = noise
    sr, parts = model.config.sampling_rate, []
    for i, line in enumerate(lines):
        torch.manual_seed(seed0 + i)
        with torch.no_grad():
            parts.append(model(**tok(line, return_tensors="pt")).waveform[0].numpy())
        parts.append(np.zeros(int(PAUSE_S * sr), np.float32))
    return np.concatenate(parts[:-1])


def main(out_dir: str, lines: list[str]):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    mms = VitsModel.from_pretrained("facebook/mms-tts-jam")
    tok = AutoTokenizer.from_pretrained("facebook/mms-tts-jam")
    sr = mms.config.sampling_rate  # 16 kHz

    # 2. voice sample (made once, then reused for every reply)
    sample = out / "voice_sample.wav"
    raw = out / "voice_sample_raw.wav"
    wavfile.write(raw, sr, mms_speak(mms, tok, [SAMPLE_TEXT], (0.667, 0.8), seed0=1))
    subprocess.run(["rubberband", "-q", "--fine", "-p", str(SHIFT_SEMITONES), str(raw), str(sample)], check=True)

    # 1. the actual speech, steadier
    src = out / "mms_steady.wav"
    wavfile.write(src, sr, mms_speak(mms, tok, lines, STEADY))

    # 3. re-voice
    vc = ChatterboxVC.from_pretrained(device="cpu")
    vc.set_target_voice(str(sample))
    with torch.inference_mode():
        audio16 = torch.from_numpy(librosa.load(src, sr=S3_SR)[0]).float()[None]
        tokens, _ = vc.s3gen.tokenizer(audio16)
        wav, _ = vc.s3gen.inference(speech_tokens=tokens, ref_dict=vc.ref_dict, n_cfm_timesteps=CFM_STEPS)
        wav = vc.watermarker.apply_watermark(wav.squeeze(0).numpy(), sample_rate=vc.sr)
    wavfile.write(out / "jamaican_voice.wav", vc.sr, wav)
    print("wrote", out / "jamaican_voice.wav")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2:])
