"""Jarvis Link v1 (presence + intercom): message checks, pairing, pinning, permissions and the voice tools.
Everything runs offline: two Link objects talk over 127.0.0.1 in this process."""
import json
import time
from types import SimpleNamespace

import pytest

from jarvis.core.link import discovery as disc
from jarvis.core.link import identity, messages, pairing
from jarvis.core.link.messages import BadMessage, make, parse
from jarvis.core.link.peers import PERMISSIONS, Peer, PeerStore
from jarvis.core.link.transport import Link, LinkError, Offline, split_address
from jarvis.core.registry import Registry
from tests.conftest import MemoryKeyring


# ---------- messages ----------
def test_message_round_trip_and_schema():
    t, b = messages.parse(messages.make("intercom", text="dinner's ready"))
    assert (t, b) == ("intercom", {"text": "dinner's ready"})
    with pytest.raises(messages.BadMessage):
        messages.make("intercom", text="x", extra="y")           # unknown field
    with pytest.raises(messages.BadMessage):
        messages.make("shutdown")                                # no such type, ever


def _env(**over):
    m = {"v": 1, "id": "a", "type": "ping", "sent": "now", "body": {}}
    m.update(over)
    return json.dumps(m)


@pytest.mark.parametrize("raw", [
    "not json", "[]", _env(type="run_command"), _env(body={"x": 1}), _env(extra=1), _env(body=[]),
    _env(type="intercom", body={"text": 5}), _env(type="intercom", body={"text": "x" * 301}),
    _env(type="pair_start", body={"device_id": "a", "name": "n", "spake": "s", "cert": "c", "port": 70000}),
    _env(type="pair_start", body={"device_id": "a", "name": "n", "spake": "s", "cert": "c", "port": True}),
    "x" * (messages.MAX_BYTES + 1), b"\xff\xfe",
])
def test_bad_messages_are_refused(raw):
    with pytest.raises(messages.BadMessage):
        messages.parse(raw)


def test_other_version_is_reported():
    with pytest.raises(messages.VersionMismatch) as e:
        messages.parse(_env(v=2, newfield=1))
    assert e.value.their_version == 2


# ---------- pairing helpers ----------
def test_codes_and_check_phrase():
    assert pairing.clean_code("123 456") == "123456" == pairing.clean_code("123-456")
    for bad in ("12345", "1234567", "abcdef", "١٢٣٤٥٦", ""):
        assert pairing.clean_code(bad) == ""
    assert len(pairing.new_code()) == 6
    a, b = "aa" * 32, "bb" * 32
    phrase = pairing.check_phrase(a, b)
    assert phrase == pairing.check_phrase(b, a) and len(phrase.split()) == 4
    assert phrase != pairing.check_phrase(a, "cc" * 32)


def test_host_pairing_tries_and_expiry():
    s = pairing.HostPairing()
    for _ in range(3):
        assert s.use_try()
    assert not s.use_try()
    s.attempt_failed()
    assert s.state == "failed" and not s.active()
    s2 = pairing.HostPairing()
    s2.expires = time.monotonic() - 1
    assert not s2.active() and s2.state == "expired"


def test_spake_needs_the_same_code():
    a, b = pairing.spake("123456"), pairing.spake("123456")
    ma, mb = a.start(), b.start()
    assert a.finish(mb) == b.finish(ma)
    c, d = pairing.spake("123456"), pairing.spake("654321")
    mc, md = c.start(), d.start()
    assert c.finish(md) != d.finish(mc)


# ---------- network rules ----------
def test_private_addresses_only():
    for ok in ("192.168.1.5", "10.0.0.2", "172.20.1.1", "169.254.3.3", "127.0.0.1", "fe80::1%12",
               "fd00::5", "::ffff:192.168.1.5"):
        assert disc.is_private_address(ok), ok
    for bad in ("8.8.8.8", "172.32.0.1", "2001:4860::1", "::ffff:8.8.8.8", "garbage", ""):
        assert not disc.is_private_address(bad), bad


def test_network_profile_parsing():
    out = "192.168.1.20|Private\n172.24.0.1|Public\n10.1.1.1|DomainAuthenticated\n8.8.8.8|Private\n\n"
    private, public = disc.parse_profiles(out)
    assert private == {"192.168.1.20", "10.1.1.1"} and public == {"172.24.0.1"}


def test_split_address():
    assert split_address("192.168.1.20") == ("192.168.1.20", 47390)
    assert split_address(" laptop:5000 ") == ("laptop", 5000)
    for bad in ("", "a b", "host:99999", "host:x"):
        with pytest.raises(LinkError):
            split_address(bad)


# ---------- peers & identity ----------
def _peer(dev="d1", name="Laptop"):
    return Peer(dev, name, "fp", "pem", "192.168.1.2", 47390)


def test_peer_store_round_trip(tmp_path):
    s = PeerStore(tmp_path / "peers.json")
    s.add(_peer())
    s.set_permission("d1", "intercom", False)
    s2 = PeerStore(tmp_path / "peers.json")
    assert s2.get("d1").name == "Laptop" and not s2.get("d1").allows("intercom")
    s2.add(_peer(name="Laptop 2"))                   # pairing again keeps the permission choice
    assert not s2.get("d1").allows("intercom") and s2.get("d1").name == "Laptop 2"
    with pytest.raises(ValueError):
        s2.set_permission("d1", "shutdown", True)
    assert s2.remove("d1") and PeerStore(tmp_path / "peers.json").all() == []


def test_presence_off_blocks_everything():
    p = _peer()
    p.permissions["presence"] = False
    assert not p.allows("intercom")


def test_broken_peers_file_pairs_nothing(tmp_path):
    (tmp_path / "peers.json").write_text("{nope")
    assert PeerStore(tmp_path / "peers.json").all() == []


def test_identity_key_is_encrypted_and_reused(tmp_path):
    kr = MemoryKeyring()
    me = identity.load_or_create(tmp_path, kr)
    assert b"ENCRYPTED" in (tmp_path / "key.pem").read_bytes()
    again = identity.load_or_create(tmp_path, kr)
    assert again.device_id == me.device_id and again.fingerprint == me.fingerprint
    sig = me.sign(b"hello")
    assert identity.verify(me.cert_pem, sig, b"hello") and not identity.verify(me.cert_pem, sig, b"other")
    new = identity.load_or_create(tmp_path, MemoryKeyring())       # password lost: new identity
    assert new.fingerprint != me.fingerprint


# ---------- two PCs on 127.0.0.1 ----------
def _make(tmp_path, name, ips=lambda: ({"127.0.0.1"}, "")):
    folder = tmp_path / name
    folder.mkdir()
    kr = MemoryKeyring()
    lk = Link(store=PeerStore(folder / "peers.json"), private_ips=ips, use_discovery=False,
              identity_loader=lambda: identity.load_or_create(folder, kr))
    lk.apply({"link_enabled": True, "link_name": name, "link_port": 0})
    for _ in range(100):
        if lk.listening or lk.status != "Off.":
            break
        time.sleep(0.05)
    return lk


@pytest.fixture
def pcs(tmp_path):
    # Collect leftover Tk objects from earlier UI tests here, on the main thread (as test_voice_assistant does).
    # Otherwise the garbage collector may run their __del__ inside a link's event-loop thread, where each Tcl
    # call waits ~1 s for a Tk thread that no longer exists; on Windows CI that stalled a whole bulk test past
    # its 30 s limit ("main thread is not in main loop" in the warnings of test_link).
    import gc
    gc.collect()
    a, b = _make(tmp_path, "Gaming"), _make(tmp_path, "Laptop")
    yield a, b
    a.stop()
    b.stop()


def _pair(a, b):
    code = a.begin_pairing()
    name, phrase = b.pair_with(f"127.0.0.1:{a.port}", code)
    return name, phrase


def test_pairing_success_same_words_both_sides(pcs):
    a, b = pcs
    name, phrase = _pair(a, b)
    st = a.pairing_status()
    assert name == "Gaming" and st["state"] == "paired" and st["peer_name"] == "Laptop"
    assert st["phrase"] == phrase
    pa, pb = a.store.all()[0], b.store.all()[0]
    assert pa.fingerprint == b.me.fingerprint and pb.fingerprint == a.me.fingerprint
    assert "PRIVATE" not in json.dumps([vars(pa), vars(pb)])        # never a private key in peers.json
    assert a.ping(pa.device_id) is True and b.ping(pb.device_id) is True
    with pytest.raises(LinkError):                                   # the code is used up
        b.pair_with(f"127.0.0.1:{a.port}", st["code"])


def test_wrong_code_and_three_tries(pcs):
    a, b = pcs
    code = a.begin_pairing()
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(3):
        with pytest.raises(LinkError, match="didn't match"):
            b.pair_with(f"127.0.0.1:{a.port}", wrong)
    assert a.pairing_status()["state"] == "failed"
    with pytest.raises(LinkError, match="isn't showing a code"):
        b.pair_with(f"127.0.0.1:{a.port}", code)                     # right code, but it's dead now
    assert a.store.all() == [] and b.store.all() == []


def test_no_code_shown_and_expired_code(pcs):
    a, b = pcs
    with pytest.raises(LinkError, match="isn't showing"):
        b.pair_with(f"127.0.0.1:{a.port}", "123456")
    code = a.begin_pairing()
    a._pairing.expires = time.monotonic() - 1
    with pytest.raises(LinkError, match="isn't showing"):
        b.pair_with(f"127.0.0.1:{a.port}", code)


# ---------- "click Link, type the code in the popup" ----------
def test_link_request_popup_then_code_links_both(pcs):
    a, b = pcs                                    # b clicks Link next to a; a's person types the code
    popups = []
    a.on_link_request = popups.append
    code = b.request_link(f"127.0.0.1:{a.port}", "Gaming")
    assert popups == ["Laptop"] and a.incoming_request()["name"] == "Laptop"
    assert b.pairing_status()["target_name"] == "Gaming" and b.pairing_status()["code"] == code
    assert a.store.all() == [] and b.store.all() == []        # asking alone links nothing
    assert a.accept_request(code[:3] + " " + code[3:]) == "Laptop"
    assert a.incoming_request() is None and b.pairing_status()["state"] == "paired"
    assert b.pairing_status()["peer_name"] == "Gaming"
    assert {p.name for p in a.store.all()} == {"Laptop"} and {p.name for p in b.store.all()} == {"Gaming"}
    assert a.ping(a.store.all()[0].device_id) is True


def test_link_request_wrong_code_keeps_popup_until_tries_run_out(pcs):
    a, b = pcs
    code = b.request_link(f"127.0.0.1:{a.port}")
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(3):
        with pytest.raises(LinkError, match="didn't match"):
            a.accept_request(wrong)
    assert a.incoming_request() is not None
    with pytest.raises(LinkError, match="isn't showing a code"):
        a.accept_request(code)                                   # code dead after 3 tries
    assert a.incoming_request() is None and a.store.all() == [] and b.store.all() == []


def test_only_the_asked_pc_may_use_the_code(tmp_path, pcs):
    a, b = pcs
    c = _make(tmp_path, "Intruder")
    try:
        code = b.request_link(f"127.0.0.1:{a.port}")
        with pytest.raises(LinkError, match="isn't showing a code"):
            c.pair_with(f"127.0.0.1:{b.port}", code)             # right code, wrong PC
        assert b.store.all() == []
    finally:
        c.stop()


def test_not_now_busy_and_link_off(tmp_path, pcs):
    a, b = pcs
    c = _make(tmp_path, "Third")
    try:
        b.request_link(f"127.0.0.1:{a.port}")
        with pytest.raises(LinkError, match="Another PC is linking"):
            c.request_link(f"127.0.0.1:{a.port}")                # one popup at a time
        assert c.pairing_status() is None
        a.decline_request()
        assert a.incoming_request() is None
        with pytest.raises(LinkError, match="said Not now"):
            b.request_link(f"127.0.0.1:{a.port}")                # quiet for a minute after Not now
        c.request_link(f"127.0.0.1:{a.port}")                    # others still can
        assert a.incoming_request()["name"] == "Third"
        a._incoming.expires = time.monotonic() - 1
        with pytest.raises(LinkError, match="ran out"):
            a.accept_request("123456")
    finally:
        c.stop()
    off = Link(store=PeerStore(tmp_path / "off.json"), use_discovery=False)
    with pytest.raises(LinkError, match="Switch on the link"):
        off.request_link("127.0.0.1:1")


def test_link_request_to_unreachable_pc(pcs):
    a, b = pcs
    with pytest.raises(LinkError, match="couldn't reach"):
        b.request_link("127.0.0.1:1")
    assert b.pairing_status() is None


def test_pin_mismatch_is_refused(pcs):
    a, b = pcs
    _pair(a, b)
    peer = b.store.all()[0]
    peer.fingerprint = "00" * 32                       # pretend a different machine answers
    with pytest.raises(LinkError, match="isn't the PC you paired"):
        b.send(peer.device_id, "intercom", {"text": "hi"})


def test_unpaired_pc_is_refused_and_told(pcs):
    a, b = pcs
    _pair(a, b)
    a.remove(a.store.all()[0].device_id)
    bid = b.store.all()[0].device_id
    with pytest.raises(LinkError, match="removed this link"):
        b.send(bid, "intercom", {"text": "hi"})
    assert b.peer_states()[0]["state"] == "removed this link"


def _intercom_on(lk, said, muted=False):
    reg = Registry()
    reg.announce = said.append
    reg.is_muted = lambda: muted
    from jarvis.pc import link_tools
    lk.on("intercom", "intercom", link_tools.make_intercom_handler(reg))


def test_intercom_spoken_with_sender_name_and_cleaned(pcs):
    a, b = pcs
    said = []
    _intercom_on(a, said)
    _pair(a, b)
    bid = b.store.all()[0].device_id
    assert b.send(bid, "intercom", {"text": "dinner's\nready\x07 " + "!" * 200})[0] == "ok"
    assert len(said) == 1 and said[0].startswith("Message from Laptop: dinner's ready ")
    assert "\n" not in said[0] and "\x07" not in said[0] and len(said[0]) < 180


def test_intercom_permission_off_and_muted(pcs):
    a, b = pcs
    said = []
    _intercom_on(a, said, muted=True)
    _pair(a, b)
    bid = b.store.all()[0].device_id
    with pytest.raises(LinkError, match="muted"):
        b.send(bid, "intercom", {"text": "hi"})
    a.store.set_permission(a.store.all()[0].device_id, "intercom", False)
    with pytest.raises(LinkError, match="doesn't allow"):
        b.send(bid, "intercom", {"text": "hi"})
    a.store.set_permission(a.store.all()[0].device_id, "presence", False)
    assert b.ping(bid) is None                         # "not sharing its status"
    assert said == []


def test_unknown_type_and_oversized_are_dropped(pcs):
    a, b = pcs
    _pair(a, b)
    bid = b.store.all()[0].device_id
    with pytest.raises(LinkError, match="couldn't do that"):
        b.send(bid, "ok", {})                          # a real type, but nothing handles it as a request

    async def big():
        ws, _ = await b._open("127.0.0.1", a.port)
        try:
            await ws.recv()
            await ws.send("x" * (messages.MAX_BYTES + 100))
            await ws.recv()
        except Exception as e:
            return type(e).__name__
        return "no error"
    assert b._run(big()) in ("ConnectionClosedError", "ConnectionClosedOK")
    assert b.ping(bid) is True                         # still works afterwards


def test_rate_limit(pcs, monkeypatch):
    a, b = pcs
    _pair(a, b)
    import jarvis.core.link.transport as tr
    monkeypatch.setattr(tr, "RATE_PER_MIN", 2)
    a._hits.clear()
    bid = b.store.all()[0].device_id
    b.ping(bid)
    b.ping(bid)
    with pytest.raises(LinkError, match="slow down"):
        b.send(bid, "ping", {})


def test_public_network_stays_closed(tmp_path):
    lk = _make(tmp_path, "Cafe", ips=lambda: (set(), "This PC's network is set to Public, so the link is off."))
    try:
        assert not lk.listening and "Public" in lk.status
        with pytest.raises(LinkError, match="Turn on"):
            lk.begin_pairing()
    finally:
        lk.stop()


def test_off_by_default(tmp_path):
    from jarvis.core import config
    assert config.DEFAULTS["link_enabled"] is False
    lk = Link(store=PeerStore(tmp_path / "p.json"), use_discovery=False)
    lk.apply(dict(config.DEFAULTS))
    assert not lk.running and lk.status == "Off."


def test_offline_peer(pcs):
    a, b = pcs
    _pair(a, b)
    bid = b.store.all()[0].device_id
    a.stop()
    with pytest.raises(Offline):
        b.send(bid, "intercom", {"text": "hi"})
    assert b.ping(bid) is False


# ---------- voice tools ----------
@pytest.fixture
def tools(monkeypatch):
    from jarvis.pc import link_tools
    peers = [_peer("d1", "Laptop"), _peer("d2", "Living room")]
    sent = []
    fake = SimpleNamespace(
        running=True, listening=True, removed_by=set(),
        store=SimpleNamespace(all=lambda: peers),
        send=lambda dev, t, body: sent.append((dev, t, body)) or ("ok", {}),
        ping=lambda dev: dev == "d1",
        on=lambda *a: None)
    monkeypatch.setattr(link_tools, "link", fake)
    r = Registry()
    link_tools.register(r, {})
    return r, sent, link_tools, peers


def test_find_peer(tools):
    _, _, lt, peers = tools
    assert lt.find_peer("the living room", peers).device_id == "d2"
    assert lt.find_peer("laptop", peers).device_id == "d1"
    assert lt.find_peer("toaster", peers) is None
    assert lt.find_peer("", peers) is None and lt.find_peer("", peers[:1]).device_id == "d1"


def test_send_intercom_tool(tools):
    r, sent, _, _ = tools
    r.begin_turn("tell the living room dinner's ready")
    assert r.call("send_intercom", {"pc": "living room", "message": "dinner's ready"})["ok"]
    assert sent == [("d2", "intercom", {"text": "dinner's ready"})]
    assert "error" in r.call("send_intercom", {"pc": "toaster", "message": "hi"})


def test_presence_tool_wraps_names_and_taints_the_turn(tools):
    r, sent, _, _ = tools
    r.begin_turn("is the laptop on? then tell it hi")
    res = r.call("linked_pcs", {})
    assert "<data>" in res["pcs"] and "Laptop: on" in res["pcs"] and "Living room: off" in res["pcs"]
    res = r.call("send_intercom", {"pc": "laptop", "message": "hi"})
    assert res["status"] == "needs_confirmation" and sent == []      # outside data in the turn: ask first


def test_topic_picks_link_tools(tools):
    r, _, lt, _ = tools
    for text in ("is the laptop on", "tell the living room dinner's ready", "which PCs are around"):
        assert lt.topic_match(text), text
    assert not lt.topic_match("what's the weather")


def test_link_tools_hidden_when_off(monkeypatch):
    from jarvis.pc import link_tools
    monkeypatch.setattr(link_tools, "link", SimpleNamespace(running=False, listening=False, on=lambda *a: None))
    r = Registry()
    link_tools.register(r, {})
    assert not {"linked_pcs", "send_intercom"} & {d["name"] for d in r.declarations()}


def test_no_voice_tool_touches_pairing_or_permissions():
    import importlib
    import pkgutil
    import jarvis.pc as pc
    r = Registry()
    for m in pkgutil.iter_modules(pc.__path__):
        mod = importlib.import_module(f"jarvis.pc.{m.name}")
        if m.name == "basic_tools":
            mod.register(r)
        elif hasattr(mod, "register"):
            mod.register(r, {})
    for n, t in r.tools.items():
        words = (n + " " + " ".join(t.parameters.get("properties", {}))).lower()
        for banned in ("pair", "permission", "unpair", "link_enabled", "allow", "remote", "peer", "volume_limit", "max_size", "favorite", "save_scare", "delete_scare"):
            assert banned not in words, (n, banned)


def test_linked_page_builds_with_fake_widgets(monkeypatch, tmp_path):
    """No Tk here: drive the Linked PCs page with stand-in widgets to catch mistakes in its logic."""
    from unittest import mock
    from jarvis.core.ui import linked_pcs_page as page
    lk = Link(store=PeerStore(tmp_path / "p.json"), use_discovery=False)
    lk.store.add(_peer())
    monkeypatch.setattr(page, "link", lk)
    said = []
    sw = SimpleNamespace(ctk=mock.MagicMock(), cfg={"link_enabled": False}, win=mock.MagicMock(),
                         _scroll=lambda tab: mock.MagicMock(), _section=lambda *a: mock.MagicMock(), _label=lambda *a, **k: mock.MagicMock(),
                         _check=lambda *a, **k: None, _entry=lambda *a, **k: None, _say=said.append,
                         _later=lambda fn: fn(), _ask_yes=lambda *a: True, h=mock.MagicMock())
    p = page.LinkedPage(sw, mock.MagicMock())
    p.refresh()
    p._link("")
    assert "Type the other PC's address" in said[-1]
    p._link("127.0.0.1:1", "Gaming")
    for _ in range(100):
        if "Switch on the link" in said[-1]:
            break
        time.sleep(0.02)
    assert "Switch on the link" in said[-1]              # link is off: plain message, no crash
    assert not p.busy and lk.pairing_status() is None
    # the switch and "Save name" save straight away
    saved = []
    monkeypatch.setattr("jarvis.core.config.save", saved.append)
    sw.switch_var = mock.MagicMock()
    p.switch = sw.switch_var
    p.switch.get.return_value = True
    p._switched()
    assert saved[-1]["link_enabled"] is True and sw.cfg["link_enabled"] is True
    assert sw.h.call.call_args[0] == ("apply", sw.cfg)
    sw.vars = {"link_name": mock.MagicMock(), "link_port": mock.MagicMock()}
    sw.vars["link_name"].get.return_value = "Carsen's PC"
    sw.vars["link_port"].get.return_value = "80"
    p._save_name()
    assert "1024 to 65535" in said[-1]
    sw.vars["link_port"].get.return_value = "47390"
    p._save_name()
    assert saved[-1]["link_name"] == "Carsen's PC" and saved[-1]["link_port"] == 47390 and said[-1] == "Saved."
    # the code box: waiting, then linked
    from jarvis.core.link import pairing as _pairing
    lk._pairing = _pairing.HostPairing(target_name="Gaming")
    p.refresh()
    assert p.code_shown
    p.code_label.configure.assert_any_call(text=f"{lk._pairing.code[:3]} {lk._pairing.code[3:]}")
    lk._pairing.state, lk._pairing.peer_name = "paired", "Gaming"
    p.refresh()
    p.code_title.configure.assert_any_call(text="Linked with Gaming")
    p._code_button()
    assert lk.pairing_status() is None and not p.code_shown
    p._set_perm("d1", "intercom", False)
    assert not lk.store.get("d1").allows("intercom")
    assert not hasattr(p, "scare_target")               # no jumpscare module loaded: no card
    from PIL import Image
    from jarvis.pc.scare_library import ScareLibrary
    lib = ScareLibrary(tmp_path / "scares")
    pic = tmp_path / "scary_foxy.png"
    Image.new("RGBA", (60, 40), (200, 90, 40, 255)).save(pic)
    sent = []
    lk.extras["jumpscare_send"] = lambda *a: "Sent to Laptop."
    lk.extras["jumpscare_preview"] = lambda *a: "Showing it here."
    lk.extras["jumpscare_send_saved"] = lambda dev, sid: sent.append((dev, sid)) or "Sent Foxy to Laptop."
    lk.extras["jumpscare_preview_saved"] = lambda sid: "Showing it here."
    lk.extras["scare_library"] = lambda: lib
    lk.store.set_permission("d1", "jumpscare", True)
    p = page.LinkedPage(sw, mock.MagicMock())
    p.refresh()
    p.scare_size.set("Fit to screen")
    p.scare_see.get.return_value = 30.0
    p._send_scare()
    assert said[-1] == "Choose a picture first."
    p.scare_picture = "face.png"
    p.scare_target.get.return_value = "Laptop"
    assert p._scare_choice() == ("fit", 30) and p.scare_to == {"Laptop": "d1"}
    p._preview_scare()
    assert said[-1] == "Showing it here."
    # saved scares: drop a picture, it fills the form named after the file; save; star; send; delete
    p.add_dropped([str(tmp_path / "notes.txt")])
    assert "Drop a picture" in said[-1]
    p.add_dropped([str(pic), str(tmp_path / "scream.mp3")])
    assert p.scare_picture == str(pic) and p.scare_sound.endswith("scream.mp3")
    p.scare_name.insert.assert_called_with(0, "Scary foxy")
    p.scare_sound = None
    p.scare_name.get.return_value = "Foxy"
    p._save_scare()
    assert lib.names() == ["Foxy"] and "Saved Foxy" in said[-1]
    p._star(lib.all()[0].id, True)
    assert lib.all()[0].favorite
    import time as _t
    p.busy = False
    p._send_random()
    for _ in range(50):
        if sent:
            break
        _t.sleep(0.02)
    assert sent == [("d1", lib.all()[0].id)]
    p._open_form(edit=lib.all()[0].id)
    p.scare_name.get.return_value = "Foxy 2"
    p._save_scare()
    assert lib.names() == ["Foxy 2"]
    p._delete_scare(lib.all()[0].id, "Foxy 2")
    assert lib.names() == []
    p._set_call_name("d1", "Carsen")
    assert lk.store.get("d1").label == "Carsen"
    p._set_scare_limits("d1", max_size="fit", volume=80)
    assert (lk.store.get("d1").scare_max_size, lk.store.get("d1").scare_volume) == ("fit", 80)
    p._remove("d1", "Laptop")
    assert lk.store.all() == []


# ---------- jumpscares: permission, per-PC limits, bulk message types ----------
def test_jumpscare_off_by_default():
    assert not _peer().allows("jumpscare")
    assert "jumpscare" in PERMISSIONS


def test_scare_limits_round_trip(tmp_path):
    s = PeerStore(tmp_path / "peers.json")
    s.add(_peer())
    assert (s.get("d1").scare_max_size, s.get("d1").scare_volume) == ("medium", 40)
    s.set_scare_limits("d1", max_size="fit", volume=75)
    s2 = PeerStore(tmp_path / "peers.json")
    assert (s2.get("d1").scare_max_size, s2.get("d1").scare_volume) == ("fit", 75)
    with pytest.raises(ValueError):
        s2.set_scare_limits("d1", max_size="huge")
    s2.set_scare_limits("d1", volume=150)
    assert s2.get("d1").scare_volume == 100
    s2.add(_peer(name="Laptop 2"))                   # pairing again keeps the limits
    assert s2.get("d1").scare_max_size == "fit"


def test_old_or_odd_peers_file_gets_scare_defaults(tmp_path):
    p = tmp_path / "peers.json"
    p.write_text(json.dumps({"peers": [{"device_id": "d1", "name": "L", "fingerprint": "f", "cert_pem": "c",
                                        "scare_max_size": "giant", "scare_volume": "loud"}]}))
    peer = PeerStore(p).get("d1")
    assert (peer.scare_max_size, peer.scare_volume) == ("medium", 40)


def test_bulk_messages_schema():
    for t, body in (("bulk_begin", {"for_type": "jumpscare", "part": "image", "bytes": 1000, "sha256": "ab" * 32}),
                    ("bulk_chunk", {"data": "QUJD"}), ("jumpscare", {"size": "fit", "see_through": 30})):
        assert parse(make(t, **body)) == (t, body)
    with pytest.raises(BadMessage):
        make("bulk_chunk", data="A" * 12001)
    with pytest.raises(BadMessage):
        make("jumpscare", size="fit", see_through=81)


# ---------- bulk transfer (files in pieces) ----------
def _bulk_on(lk, got, ready=None, parts=None):
    def fn(peer, body, blobs):
        got.append((peer.name, body, blobs))
        return "ok", {}
    lk.on("jumpscare", "jumpscare", fn, parts=parts or {"image": 50_000, "sound": 10_000}, ready=ready)


def _bulk_pair(pcs, allow=True):
    a, b = pcs
    _pair(a, b)
    if allow:
        a.store.set_permission(a.store.all()[0].device_id, "jumpscare", True)
    return b.store.all()[0].device_id


BODY = {"size": "fit", "see_through": 30}


def test_bulk_success(pcs):
    a, b = pcs
    got = []
    _bulk_on(a, got)
    bid = _bulk_pair(pcs)
    img, snd = bytes(range(256)) * 117 + b"x", b"\x01\x02" * 2500
    assert b.send_bulk(bid, "jumpscare", BODY, {"image": img, "sound": snd})[0] == "ok"
    assert got == [("Laptop", BODY, {"image": img, "sound": snd})]


def test_bulk_permission_off_refused_before_data(pcs):
    a, b = pcs
    got = []
    _bulk_on(a, got)
    bid = _bulk_pair(pcs, allow=False)
    with pytest.raises(LinkError, match="doesn't allow"):
        b.send_bulk(bid, "jumpscare", BODY, {"image": b"x" * 100})
    assert got == []


def test_bulk_ready_refusal(pcs):
    a, b = pcs
    got = []
    _bulk_on(a, got, ready=lambda peer: "busy")
    bid = _bulk_pair(pcs)
    with pytest.raises(LinkError, match="Wait"):
        b.send_bulk(bid, "jumpscare", BODY, {"image": b"x" * 100})
    assert got == []


@pytest.mark.parametrize("parts", [{"image": b"x" * 50_001}, {"other": b"x"}])
def test_bulk_declared_too_big_or_unknown_part(pcs, parts):
    a, b = pcs
    got = []
    _bulk_on(a, got)
    bid = _bulk_pair(pcs)
    with pytest.raises(LinkError, match="safety checks"):
        b.send_bulk(bid, "jumpscare", BODY, parts)
    assert got == []


def test_bulk_older_jarvis_says_update(pcs):
    a, b = pcs
    bid = _bulk_pair(pcs)                 # a has no jumpscare handler (like an older Jarvis)
    with pytest.raises(LinkError, match="Update Jarvis"):
        b.send_bulk(bid, "jumpscare", BODY, {"image": b"x"})


def _raw_bulk(b, a, steps, timeout=5):
    """Connect to a as b, authenticate, then send the given raw messages; return the last reply type."""
    import asyncio
    from jarvis.core.link.transport import auth_payload
    peer = b.store.all()[0]

    async def run():
        ws, _ = await b._open("127.0.0.1", a.port)
        try:
            _, hb = messages.parse(await ws.recv())
            await ws.send(messages.make("auth", device_id=b.me.device_id,
                                        sig=b.me.sign(auth_payload(hb["nonce"], peer.fingerprint, b.me.device_id))))
            last = None
            for kind, msg in steps:
                if kind == "send":
                    await ws.send(msg)
                elif kind == "recv":
                    last = messages.parse(await asyncio.wait_for(ws.recv(), timeout))[0]
                elif kind == "sleep":
                    await asyncio.sleep(msg)
            return last
        except Exception as e:
            return type(e).__name__
        finally:
            await ws.close()
    return b._run(run(), timeout=30)


def _begin(part, data, declared=None, sha=None):
    import hashlib
    return messages.make("bulk_begin", for_type="jumpscare", part=part, bytes=declared or len(data),
                         sha256=sha or hashlib.sha256(data).hexdigest())


def _chunk(data):
    import base64
    return messages.make("bulk_chunk", data=base64.b64encode(data).decode())


def test_bulk_more_bytes_than_declared_or_bad_hash(pcs):
    a, b = pcs
    got = []
    _bulk_on(a, got)
    _bulk_pair(pcs)
    data = b"y" * 1000
    over = [("send", _begin("image", data)), ("recv", None), ("send", _chunk(data[:600])),
            ("send", _chunk(data)), ("recv", None)]
    assert _raw_bulk(b, a, over) == "error"
    bad = [("send", _begin("image", data, sha="0" * 64)), ("recv", None), ("send", _chunk(data)), ("recv", None)]
    assert _raw_bulk(b, a, bad) == "error"
    dup = [("send", _begin("image", data)), ("recv", None), ("send", _chunk(data)),
           ("send", _begin("image", data)), ("recv", None)]
    assert _raw_bulk(b, a, dup) == "error"
    plain = [("send", messages.make("jumpscare", **BODY)), ("recv", None)]
    assert _raw_bulk(b, a, plain) == "error"             # bulk-only type sent without its files
    assert got == []


def test_bulk_stalled_sender_times_out(pcs, monkeypatch):
    import jarvis.core.link.transport as tr
    monkeypatch.setattr(tr, "BULK_TIMEOUT_S", 0.5)
    a, b = pcs
    got = []
    _bulk_on(a, got)
    bid = _bulk_pair(pcs)
    data = b"z" * 2000
    stall = [("send", _begin("image", data)), ("recv", None), ("send", _chunk(data[:100])), ("sleep", 1.0),
             ("recv", None)]
    assert _raw_bulk(b, a, stall) in ("error", "ConnectionClosedOK", "ConnectionClosedError")
    assert b.send_bulk(bid, "jumpscare", BODY, {"image": data})[0] == "ok"      # not stuck "busy"
    assert len(got) == 1


def test_popup_digit_boxes_take_typing_and_paste():
    from jarvis.core.ui.link_request import spread_digits
    empty = [""] * 6
    assert spread_digits("4", 0, empty) == (["4", "", "", "", "", ""], 1)
    assert spread_digits("482 913", 0, empty) == (list("482913"), 5)          # pasted with a space
    assert spread_digits("482-913", 2, empty) == (["", "", "4", "8", "2", "9"], 5)   # extra digits dropped
    assert spread_digits("x", 3, list("123456")) == (["1", "2", "3", "", "5", "6"], 3)


def test_popup_links_and_not_now(monkeypatch):
    """The popup with stand-in widgets: Not now declines; a typed code links; a wrong code says so."""
    from unittest import mock
    from jarvis.core.ui import link_request
    lk = mock.MagicMock()
    lk.incoming_request.return_value = {"name": "Laptop", "seconds_left": 290}
    pop = link_request.LinkRequestPopup(mock.MagicMock(), None, "Laptop", lk=lk)
    pop.boxes = [mock.MagicMock() for _ in range(6)]
    for b, d in zip(pop.boxes, "48291"):
        b.get.return_value = d
    pop.boxes[5].get.return_value = ""
    pop.link_now()
    assert not pop.busy and not lk.accept_request.called       # only 5 digits
    pop.boxes[5].get.return_value = "3"
    lk.accept_request.return_value = "Laptop"
    pop.link_now()
    for _ in range(100):
        if pop.result:
            break
        time.sleep(0.01)
    lk.accept_request.assert_called_with("482913")
    assert pop.result == (True, "Laptop")
    lk.accept_request.side_effect = LinkError("That code didn't match.")
    pop.result, pop.busy = None, False
    pop.link_now()
    for _ in range(100):
        if pop.result:
            break
        time.sleep(0.01)
    assert pop.result == (False, "That code didn't match.")
    pop.busy = False
    pop.not_now()
    assert lk.decline_request.called
