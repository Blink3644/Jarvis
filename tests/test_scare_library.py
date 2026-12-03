"""Saved scares (on the sender PC) and the voice tools that send them."""
import io
import random
import wave
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image

from jarvis.pc import jumpscare as js
from jarvis.pc import scare_library as sl


@pytest.fixture
def files(tmp_path):
    pic = tmp_path / "scary_foxy.png"
    Image.new("RGBA", (300, 200), (180, 80, 40, 255)).save(pic)
    snd = tmp_path / "scream.wav"
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(24000)
        w.writeframes(np.full(2400, 9000, np.int16).tobytes())
    snd.write_bytes(buf.getvalue())
    return SimpleNamespace(pic=pic, snd=snd, dir=tmp_path)


@pytest.fixture
def lib(tmp_path):
    return sl.ScareLibrary(tmp_path / "scares")


def test_name_from_file():
    assert sl.name_from_file(r"C:\Users\x\Downloads\scary_foxy.png") == "Scary foxy"
    assert sl.name_from_file("ghost-v2.final.webp") == "Ghost v2 final"
    assert sl.clean_name("  Fo<x>y\n ") == "Foxy"


def test_add_survives_reload_and_originals_deleted(lib, files):
    s = lib.add("Foxy", files.pic, files.snd, size="medium", see_through=25, favorite=True)
    files.pic.unlink()
    files.snd.unlink()
    again = sl.ScareLibrary(lib.folder)
    got = again.get(s.id)
    assert (got.name, got.size, got.see_through, got.favorite, got.has_sound) == ("Foxy", "medium", 25, True, True)
    image, sound = again.files(s.id)
    assert js.read_image(image).size == (300, 200) and len(js.read_sound(sound)) == 2400


def test_add_refuses_bad_input(lib, files):
    with pytest.raises(js.BadMedia, match="name"):
        lib.add("  ", files.pic)
    lib.add("Foxy", files.pic)
    with pytest.raises(js.BadMedia, match="already"):
        lib.add("foxy", files.pic)
    (files.dir / "bad.png").write_text("nope")
    with pytest.raises(js.BadMedia, match="couldn't open that picture"):
        lib.add("Bad", files.dir / "bad.png")
    assert lib.names() == ["Foxy"]


def test_update_delete_and_order(lib, files):
    a = lib.add("Ghost", files.pic)
    b = lib.add("Foxy", files.pic, files.snd)
    lib.update(a.id, favorite=True, size="small", see_through=99)
    assert [s.name for s in lib.all()] == ["Ghost", "Foxy"]            # favourites first
    assert lib.get(a.id).see_through == js.SEE_THROUGH_MAX
    lib.update(b.id, remove_sound=True, name="Foxy 2")
    assert not lib.get(b.id).has_sound and lib.files(b.id)[1] is None and lib.get(b.id).name == "Foxy 2"
    with pytest.raises(js.BadMedia, match="already"):
        lib.update(b.id, name="ghost")
    assert lib.delete(a.id) and not (lib.folder / f"{a.id}.png").exists()
    assert sl.ScareLibrary(lib.folder).names() == ["Foxy 2"]


def test_find_and_random(lib, files):
    lib.add("Foxy", files.pic)
    lib.add("Creepy face", files.pic)
    assert lib.find("foxie").name == "Foxy"             # speech-to-text spelling
    assert lib.find("Freddy") is None
    assert lib.pick_random(random.Random(1)).name in ("Foxy", "Creepy face")    # no favourites: any
    lib.update(lib.find("Foxy").id, favorite=True)
    assert {lib.pick_random(random.Random(i)).name for i in range(20)} == {"Foxy"}


def test_broken_library_file(lib, files):
    lib.add("Foxy", files.pic)
    (lib.folder / "scares.json").write_text("{nope")
    assert sl.ScareLibrary(lib.folder).all() == []


@pytest.mark.parametrize("text,want", [("", True), ("random", True), ("a random favourite", True),
                                       ("any of my favorites", True), ("Foxy", False), ("creepy face", False)])
def test_wants_random(text, want):
    assert js._wants_random(text) is want


# ---------- voice, over a real link (two Link objects on 127.0.0.1) ----------
@pytest.fixture
def voice(tmp_path, monkeypatch, files):
    import jarvis.core.link as core_link
    from jarvis.core.registry import Registry
    from tests.test_link import _make, _pair
    a, b = _make(tmp_path, "DESKTOP-8KF2"), _make(tmp_path, "Laptop")
    _pair(a, b)
    a.store.set_permission(a.store.all()[0].device_id, "jumpscare", True)
    events = []
    reg = Registry()
    reg.ui_event = lambda name, data: events.append(data)
    reg.is_muted = lambda: False
    clock = [0.0]
    ready, handle = js.make_handler(reg, clock=lambda: clock[0])
    a.on("jumpscare", "jumpscare", handle, parts={"image": js.IMAGE_MAX_BYTES, "sound": js.SOUND_MAX_BYTES},
         ready=ready)
    monkeypatch.setattr(core_link, "link", b)
    lib = sl.ScareLibrary(tmp_path / "scares")
    monkeypatch.setattr(sl, "_library", lib)
    b.store.set_call_name(b.store.all()[0].device_id, "Carsen")
    yield SimpleNamespace(a=a, b=b, events=events, lib=lib, clock=clock, files=files)
    a.stop()
    b.stop()


def test_voice_jumpscare_by_names(voice):
    v = voice
    v.lib.add("Foxy", v.files.pic, size="small", see_through=10)
    out = js.jumpscare_pc("Carsen", "Foxy")
    assert out == {"ok": True, "message": "Sent Foxy to Carsen."}
    assert v.events[0]["size"] == "small" and v.events[0]["see_through"] == 10


def test_voice_random_favourite_and_errors(voice):
    v = voice
    assert "no saved scares" in js.jumpscare_pc("Carsen", "Foxy")["error"]
    v.lib.add("Foxy", v.files.pic, favorite=True)
    v.lib.add("Ghost", v.files.pic)
    assert "Which PC" in js.jumpscare_pc("Bob", "Foxy")["error"]
    assert "Foxy, Ghost" in js.jumpscare_pc("Carsen", "Freddy")["error"]
    assert js.jumpscare_pc("carsen's pc", "a random favourite")["message"] == "Sent Foxy to Carsen."
    assert js.list_scares() == {"scares": ["Foxy (favourite)", "Ghost"]}


def test_voice_tools_registered_with_topic_and_hints(voice):
    from jarvis.core.registry import Registry
    import jarvis.core.link as core_link
    v = voice
    v.lib.add("Foxy", v.files.pic)
    r = Registry()
    js.register(r, {})
    assert {"jumpscare_pc", "list_scares"} <= set(r.tools)
    assert not r.tools["list_scares"].side_effect and r.tools["jumpscare_pc"].side_effect
    assert {"Foxy", "Carsen"} <= r.hint_words
    assert js.topic_match("hey jarvis jumpscare carsen with foxy") and not js.topic_match("what time is it")
    assert core_link.link.extras["scare_library"]() is v.lib


def test_peer_call_name(tmp_path):
    from jarvis.core.link.peers import Peer, PeerStore, clean_call_name
    s = PeerStore(tmp_path / "p.json")
    s.add(Peer("d1", "DESKTOP-8KF2", "fp", "pem"))
    s.set_call_name("d1", "  Carsen<script>  ")
    assert PeerStore(tmp_path / "p.json").get("d1").label == "Carsenscript"
    assert clean_call_name("x" * 50) == "x" * 30
    from jarvis.pc.link_tools import find_peer
    assert find_peer("carsen's computer", s.all()).device_id == "d1"
    assert find_peer("desktop 8kf2", s.all()).device_id == "d1"
