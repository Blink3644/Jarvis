"""The link itself: a TLS WebSocket server + client on one port (default 47390), running on its own
asyncio thread so Jarvis's voice and UI never wait on the network.

Every connection carries ONE request:
  server -> hello {device_id, name, nonce}
  client -> auth {device_id, sig}      (signs nonce + server fingerprint with its own key)
  client -> ping | intercom | ...      (a fixed message type, see messages.py)
  server -> pong | ok | error
or a bulk request (a file sent in pieces, e.g. a jumpscare picture), still one request per connection:
  client -> bulk_begin {for_type, part, bytes, sha256}   server -> ok | error   (checked BEFORE any data)
  client -> bulk_chunk {data} ... (no answers)            ... repeated for each part ...
  client -> <for_type> {body}                             server -> the handler's reply
or a link request ("<PC> wants to link", no secret): pair_request -> ok | error
or, while the other PC shows a pairing code: pair_start / pair_reply / pair_confirm / pair_done.

Who is who:
- The client pins the server's certificate fingerprint (saved at pairing) right after TLS connects.
- The server checks the client's signature against the certificate saved at pairing. Together this is
  the "pinned mutual TLS" of the design, done in our code instead of OpenSSL's CA machinery, because
  there is no certificate authority here and the pin list changes while running.
Anything a peer sends is data: handlers get a checked body and the peer's name, nothing else, and no
handler can reach the AI, notes, routines, settings or the pairing list.
"""
import asyncio
import base64
import collections
import hashlib
import hmac
import re
import logging
import secrets
import socket
import threading
import time

from ..safe_text import safe_line
from . import discovery as disc
from . import identity as ident
from . import pairing
from .messages import BULK_MAX, CHUNK_CHARS, MAX_BYTES, BadMessage, VersionMismatch, make, parse
from .peers import Peer, PeerStore

log = logging.getLogger(__name__)
_wslog = logging.getLogger("jarvis.link.websockets")   # quiet: one line per connection is noise
_wslog.setLevel(logging.WARNING)

DEFAULT_PORT = 47390
RATE_PER_MIN = 30
CHECK_EVERY_S = 60          # re-check the network type and ping paired PCs this often
TIMEOUT_S = 5
BULK_TIMEOUT_S = 20         # a whole bulk transfer (all pieces) must arrive within this
CHUNK_BYTES = CHUNK_CHARS // 4 * 3
_SHA = re.compile(r"[0-9a-f]{64}")


class LinkError(Exception):
    """A plain sentence for the user."""


class Offline(LinkError):
    pass


def auth_payload(nonce: str, server_fp: str, client_id: str) -> bytes:
    return "|".join(("jarvis-link-auth-v1", nonce, server_fp, client_id)).encode()


def default_name() -> str:
    return safe_line(socket.gethostname(), 40, "Jarvis PC")


def _valid_id(dev) -> bool:
    return isinstance(dev, str) and 0 < len(dev) <= 64 and dev.isascii() and dev.isalnum()


def split_address(text: str) -> tuple[str, int]:
    """'192.168.1.20' or 'laptop:47390' -> (host, port)."""
    t = str(text or "").strip()
    host, _, port = t.rpartition(":") if t.count(":") == 1 else (t, "", "")
    try:
        p = int(port) if port else DEFAULT_PORT
    except ValueError:
        p = -1
    if not host or not 0 < p < 65536 or any(c.isspace() for c in host):
        raise LinkError("Type the other PC's address, like 192.168.1.20 (or its computer name).")
    return host, p


class Link:
    def __init__(self, store: PeerStore | None = None, private_ips=None, use_discovery: bool = True,
                 identity_loader=None):
        self._store = store
        self._private_ips = private_ips or disc.private_local_ips
        self._use_discovery = use_discovery
        self._identity_loader = identity_loader or ident.load_or_create
        self.handlers: dict[str, tuple] = {}         # type -> (permission, fn, parts, ready)
        self._bulk_busy = False
        self.extras: dict[str, callable] = {}         # module hooks for the settings page (e.g. send a jumpscare)
        self.me: ident.Identity | None = None
        self.name = ""
        self.port = 0              # the port we listen on (real one once open)
        self.want_port = DEFAULT_PORT
        self.status = "Off."
        self.listening = False
        self.online: dict[str, bool | None] = {}     # device id -> True on / False off / None not sharing
        self.removed_by: set[str] = set()            # PCs that refused us because they removed the link
        self.discovery = disc.Discovery() if use_discovery else None
        self._pairing: pairing.HostPairing | None = None     # we show a code (we clicked Link)
        self._incoming: pairing.LinkRequest | None = None     # another PC asked us to link (the popup)
        self._not_now: dict[str, float] = {}                  # device id -> no new popup until this time
        self.on_link_request = None                           # set by the app: shows the popup (any thread)
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._main_task = None
        self._server = None
        self._ips: set[str] = set()
        self._hits: dict[str, collections.deque] = {}
        self._lock = threading.RLock()
        self._wake = None

    # ---------- setup ----------
    @property
    def store(self) -> PeerStore:
        if self._store is None:
            self._store = PeerStore()
        return self._store

    @property
    def running(self) -> bool:
        return self._loop is not None

    def on(self, type_: str, permission: str, fn, parts: dict[str, int] | None = None, ready=None) -> None:
        """Modules (pc/, later minecraft/) handle a message type: fn(peer, body) -> (reply_type, reply_body).
        The core checks the peer's permission first; fn only ever sees checked data.

        With `parts` ({part name: max bytes}) the type only arrives as a bulk transfer and fn gets
        fn(peer, body, blobs) with the received bytes per part. `ready(peer)` may return an error code
        (e.g. "busy", "muted") to refuse before any data is accepted."""
        from .messages import SCHEMAS
        from .peers import PERMISSIONS
        if type_ not in SCHEMAS or permission not in PERMISSIONS:
            raise ValueError(f"unknown message type or permission: {type_}, {permission}")
        self.handlers[type_] = (permission, fn, dict(parts) if parts else None, ready)

    def apply(self, cfg: dict) -> None:
        """Start, stop or restart to match the settings. Never raises: on failure the status says why."""
        try:
            want = bool(cfg.get("link_enabled"))
            name = safe_line(cfg.get("link_name"), 40) or default_name()
            port = int(cfg.get("link_port", DEFAULT_PORT))
            if not want:
                self.stop()
                self.status = "Off."
                return
            if self.running and name == self.name and port == self.want_port:
                return
            self.stop()
            self.name, self.want_port = name, port
            self.me = self._identity_loader()
            self._start_loop()
        except Exception:
            log.exception("link failed to start")
            self.stop()
            self.status = "The link couldn't start. Details are in the log."

    def _start_loop(self):
        loop = asyncio.new_event_loop()
        ready = threading.Event()

        def run():
            asyncio.set_event_loop(loop)
            self._wake = asyncio.Event()
            self._main_task = loop.create_task(self._main())
            ready.set()
            loop.run_forever()
            loop.close()
        self._loop = loop
        self._thread = threading.Thread(target=run, name="jarvis-link", daemon=True)
        self._thread.start()
        ready.wait(5)

    def stop(self) -> None:
        loop, self._loop = self._loop, None
        if loop is None:
            return

        async def shutdown():
            if self._main_task:
                self._main_task.cancel()
            await self._close_server()
        try:
            asyncio.run_coroutine_threadsafe(shutdown(), loop).result(5)
        except Exception:
            log.debug("link shutdown", exc_info=True)
        loop.call_soon_threadsafe(loop.stop)
        if self._thread:
            self._thread.join(5)
        self._thread = None
        self._pairing = None
        self._incoming = None
        self.listening = False
        self.online.clear()
        self.status = "Off."

    def recheck(self) -> None:
        """Check the network again now (e.g. the settings page was opened)."""
        if self._loop and self._wake:
            self._loop.call_soon_threadsafe(self._wake.set)

    # ---------- background: network check, server, presence ----------
    async def _main(self):
        loop = asyncio.get_running_loop()
        while True:
            try:
                ips, why = await loop.run_in_executor(None, self._private_ips)
                ips = set(ips)
                if ips != self._ips or not self.listening:
                    await self._close_server()
                    self._ips = ips
                    if ips:
                        await self._open_server(ips)
                    else:
                        self.status = why or "No home network connection found."
                if self.listening:
                    await self._presence_round()
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("link check failed")
            self._wake.clear()
            try:
                await asyncio.wait_for(self._wake.wait(), CHECK_EVERY_S)
            except asyncio.TimeoutError:
                pass

    async def _open_server(self, ips):
        from websockets.asyncio.server import serve
        try:
            self._server = await serve(self._serve, host=sorted(ips), port=self.want_port, ssl=self.me.server_ssl(),
                                       max_size=MAX_BYTES, ping_interval=None, compression=None,
                                       close_timeout=2, open_timeout=TIMEOUT_S, logger=_wslog)
        except OSError:
            log.exception("link server could not open port %s", self.want_port)
            self.status = (f"Port {self.want_port} is already in use on this PC, so the link is off. "
                           "Pick another port below, Save, and use the same port when adding this PC by address.")
            return
        self.port = self._server.sockets[0].getsockname()[1]
        self.listening = True
        self.status = "On. Paired PCs on your home network can reach this one."
        if self.discovery:
            try:
                await asyncio.get_running_loop().run_in_executor(
                    None, self.discovery.start, ips, self.port, self.me.device_id, self.name)
            except Exception:
                log.exception("mDNS announce failed")
                self.status += " (Automatic finding is off, so add PCs by address.)"
        log.info("link listening on port %s (%d address(es))", self.port, len(ips))

    async def _close_server(self):
        self.listening = False
        if self.discovery:
            try:
                await asyncio.get_running_loop().run_in_executor(None, self.discovery.stop)
            except Exception:
                log.debug("discovery stop", exc_info=True)
        srv, self._server = self._server, None
        if srv:
            srv.close()
            try:
                await asyncio.wait_for(srv.wait_closed(), 3)
            except Exception:
                pass

    async def _presence_round(self):
        peers = self.store.all()
        if peers:
            await asyncio.gather(*(self._ping(p) for p in peers), return_exceptions=True)

    async def _ping(self, peer: Peer):
        try:
            t, b = await self._request(peer, "ping", {})
            self.online[peer.device_id] = t == "pong"
        except Offline:
            self.online[peer.device_id] = False
        except LinkError:
            self.online[peer.device_id] = None
        return self.online.get(peer.device_id)

    # ---------- server side ----------
    def _rate_ok(self, ip: str) -> bool:
        now = time.monotonic()
        with self._lock:
            q = self._hits.setdefault(ip, collections.deque())
            while q and now - q[0] > 60:
                q.popleft()
            if len(q) >= RATE_PER_MIN:
                return False
            q.append(now)
            return True

    @staticmethod
    async def _recv(ws, timeout=TIMEOUT_S * 2):
        return parse(await asyncio.wait_for(ws.recv(), timeout))

    @staticmethod
    async def _error(ws, code, message=""):
        try:
            await ws.send(make("error", code=code, message=message))
        except Exception:
            pass

    async def _serve(self, ws):
        from websockets.exceptions import ConnectionClosed
        ip = (ws.remote_address or ("",))[0]
        if not disc.is_private_address(ip):
            log.warning("link: refused a connection from outside the home network")
            return
        if not self._rate_ok(ip):
            return await self._error(ws, "rate_limited")
        try:
            nonce = secrets.token_hex(16)
            await ws.send(make("hello", device_id=self.me.device_id, name=self.name, nonce=nonce))
            t, b = await self._recv(ws)
            if t == "pair_start":
                return await self._host_pair(ws, ip, b)
            if t == "pair_request":
                return await self._host_request(ws, ip, b)
            if t != "auth":
                return await self._error(ws, "bad_message")
            peer = self.store.get(b["device_id"])
            if not peer or not ident.verify(peer.cert_pem, b["sig"],
                                            auth_payload(nonce, self.me.fingerprint, peer.device_id)):
                log.info("link: refused a PC that isn't paired with this one")
                return await self._error(ws, "not_paired")
            if not peer.permissions.get("presence"):
                return await self._error(ws, "not_allowed")
            t, b = await self._recv(ws)
            if t == "bulk_begin":
                await self._serve_bulk(ws, peer, b)
            else:
                await ws.send(await self._dispatch(peer, t, b))
            self.store.update_seen(peer.device_id, ip)
            self.online[peer.device_id] = True
            self.removed_by.discard(peer.device_id)
        except VersionMismatch:
            await self._error(ws, "version")
        except BadMessage as e:
            log.info("link: dropped a bad message (%s)", e)
            await self._error(ws, "bad_message")
        except (asyncio.TimeoutError, ConnectionClosed):
            pass
        except Exception:
            log.exception("link: request failed")
            await self._error(ws, "failed")

    async def _dispatch(self, peer: Peer, t: str, body: dict, blobs: dict | None = None) -> str:
        if t == "ping":
            return make("pong", name=self.name)
        entry = self.handlers.get(t)
        if not entry:
            return make("error", code="unknown_type", message="")
        perm, fn, parts, _ready = entry
        if bool(parts) != (blobs is not None):          # bulk-only type sent plain, or the other way round
            return make("error", code="bad_message", message="")
        if not peer.allows(perm):
            log.info("link: %s from %s refused (not allowed in settings)", t, peer.name)
            return make("error", code="not_allowed", message="")
        log.info("link: %s from %s", t, peer.name)          # never the message text
        try:
            args = (peer, dict(body)) if blobs is None else (peer, dict(body), blobs)
            rt, rb = await asyncio.get_running_loop().run_in_executor(None, fn, *args)
            return make(rt, **rb)
        except Exception:
            log.exception("link handler for %s failed", t)
            return make("error", code="failed", message="")

    async def _serve_bulk(self, ws, peer: Peer, first: dict) -> None:
        """Receive a file sent in pieces. Who may send it, and whether this PC is ready, is checked before
        any data is accepted; every piece is checked against the declared sizes and hashes."""
        for_type = first["for_type"]
        entry = self.handlers.get(for_type)
        if not entry or not entry[2]:
            return await self._error(ws, "unknown_type")
        perm, _fn, parts, ready = entry
        if not peer.allows(perm):
            log.info("link: %s from %s refused (not allowed in settings)", for_type, peer.name)
            return await self._error(ws, "not_allowed")
        if self._bulk_busy:
            return await self._error(ws, "busy")
        code = ready(peer) if ready else None
        if code:
            return await self._error(ws, code)
        self._bulk_busy = True
        try:
            async with asyncio.timeout(BULK_TIMEOUT_S):
                blobs, total, b = {}, 0, first
                while True:
                    part, size, sha = b["part"], b["bytes"], b["sha256"]
                    if (b["for_type"] != for_type or part not in parts or part in blobs or not 0 < size <= parts[part]
                            or total + size > BULK_MAX or not _SHA.fullmatch(sha)):
                        log.info("link: %s from %s refused (bad piece list)", for_type, peer.name)
                        return await self._error(ws, "bad_message")
                    await ws.send(make("ok"))
                    buf = bytearray()
                    while len(buf) < size:
                        t, c = await self._recv(ws, BULK_TIMEOUT_S)
                        if t != "bulk_chunk":
                            return await self._error(ws, "bad_message")
                        try:
                            data = base64.b64decode(c["data"], validate=True)
                        except ValueError:
                            return await self._error(ws, "bad_message")
                        if not data or len(buf) + len(data) > size:
                            log.info("link: %s from %s refused (more data than declared)", for_type, peer.name)
                            return await self._error(ws, "bad_message")
                        buf += data
                    if not hmac.compare_digest(hashlib.sha256(buf).hexdigest(), sha):
                        log.info("link: %s from %s refused (damaged in transfer)", for_type, peer.name)
                        return await self._error(ws, "bad_message")
                    blobs[part], total = bytes(buf), total + size
                    del buf
                    t, b = await self._recv(ws, BULK_TIMEOUT_S)
                    if t == "bulk_begin":
                        continue
                    if t != for_type:
                        return await self._error(ws, "bad_message")
                    break
                reply = await self._dispatch(peer, t, b, blobs)
            await ws.send(reply)
        except TimeoutError:
            log.info("link: %s from %s took too long; dropped", for_type, peer.name)
            await self._error(ws, "bad_message")
        finally:
            self._bulk_busy = False

    async def _host_request(self, ws, ip, b):
        """Another PC asks to link: remember it and show the popup. Grants nothing; the person here still has
        to type the code that PC shows. One request at a time, and "Not now" keeps a PC quiet for a minute."""
        dev = b["device_id"]
        if not _valid_id(dev) or dev == self.me.device_id:
            return await self._error(ws, "bad_message")
        now = time.monotonic()
        with self._lock:
            if self._not_now.get(dev, 0) > now:
                return await self._error(ws, "not_now")
            r = self._incoming
            if r and r.active() and r.device_id != dev:
                return await self._error(ws, "busy")
            name = safe_line(b["name"], 40, "Jarvis PC")
            self._incoming = pairing.LinkRequest(dev, name, ip, b["port"])
        await ws.send(make("ok"))
        log.info("link: %s asked to link", name)
        cb = self.on_link_request
        if cb:
            try:
                cb(name)
            except Exception:
                log.exception("link: couldn't show the link request")

    async def _host_pair(self, ws, ip, b):
        s = self._pairing
        if not s or not s.active():
            return await self._error(ws, "no_pairing")
        if s.busy:
            return await self._error(ws, "busy")
        if (not _valid_id(b["device_id"]) or b["device_id"] == self.me.device_id
                or (s.target_id and b["device_id"] != s.target_id) or not s.use_try()):
            return await self._error(ws, "no_pairing")
        s.busy, ok = True, False
        try:
            try:
                client_fp = ident.fingerprint(b["cert"])
                client_pem = ident.clean_pem(b["cert"])
                sp = pairing.spake(s.code)
                mine = sp.start()
                key = sp.finish(base64.b64decode(b["spake"], validate=True))
            except Exception:
                log.info("link: pairing attempt with a bad message")
                return await self._error(ws, "bad_message")
            await ws.send(make("pair_reply", spake=base64.b64encode(mine).decode("ascii")))
            t, c = await self._recv(ws, 20)
            if t != "pair_confirm":
                return await self._error(ws, "bad_message")
            want = pairing.confirm_mac(key, "client", client_fp, self.me.fingerprint, b["device_id"],
                                       self.me.device_id)
            if not hmac.compare_digest(want, c["mac"]):
                log.info("link: pairing attempt with the wrong code (%d tries left)", s.tries_left)
                return await self._error(ws, "wrong_code")
            await ws.send(make("pair_done", mac=pairing.confirm_mac(
                key, "server", client_fp, self.me.fingerprint, b["device_id"], self.me.device_id)))
            name = safe_line(b["name"], 40, "Jarvis PC")
            self.store.add(Peer(b["device_id"], name, client_fp, client_pem, ip, b["port"]))
            self.removed_by.discard(b["device_id"])
            self.online[b["device_id"]] = True
            s.state, s.peer_name, s.phrase = "paired", name, pairing.check_phrase(self.me.fingerprint, client_fp)
            ok = True
            log.info("link: paired with %s", name)
        finally:
            s.busy = False
            if not ok:
                s.attempt_failed()

    # ---------- client side ----------
    async def _open(self, host, port):
        from websockets.asyncio.client import connect
        ws = await connect(f"wss://{host}:{port}/", ssl=ident.Identity.client_ssl(), proxy=None,
                           open_timeout=TIMEOUT_S, ping_interval=None, compression=None, close_timeout=2,
                           max_size=MAX_BYTES, logger=_wslog)
        der = ws.transport.get_extra_info("ssl_object").getpeercert(binary_form=True)
        return ws, der

    def _where(self, peer: Peer) -> tuple[str, int]:
        if self.discovery:
            for f in self.discovery.snapshot():
                if f["device_id"] == peer.device_id:
                    return f["address"], f["port"]
        return peer.address, peer.port or DEFAULT_PORT

    async def _request(self, peer: Peer, t: str, body: dict, parts: dict[str, bytes] | None = None):
        host, port = self._where(peer)
        if not host:
            raise Offline(f"I can't find {peer.name} on the network.")
        try:
            ws, der = await self._open(host, port)
        except Exception as e:
            log.info("link: %s not reachable (%s)", peer.name, type(e).__name__)
            raise Offline(f"{peer.name} isn't on, or Jarvis isn't running there.") from None
        try:
            if ident.fingerprint(der) != peer.fingerprint:
                log.warning("link: %s answered with a different certificate; refused", peer.name)
                raise LinkError(f"Something answered as {peer.name}, but it isn't the PC you paired. If Jarvis was "
                                f"reinstalled there, remove it in Settings > Linked PCs and pair again.")
            ht, hb = await self._recv(ws)
            if ht == "error":                          # refused before saying hello (e.g. too many requests)
                rt, rb = ht, hb
            elif ht != "hello" or hb["device_id"] != peer.device_id:
                raise LinkError(f"{peer.name} didn't answer properly.")
            else:
                await ws.send(make("auth", device_id=self.me.device_id,
                                   sig=self.me.sign(auth_payload(hb["nonce"], peer.fingerprint, self.me.device_id))))
                if parts:
                    rt, rb = await self._send_parts(ws, t, body, parts)
                else:
                    await ws.send(make(t, **body))
                    rt, rb = await self._recv(ws)
        except VersionMismatch:
            raise LinkError(f"{peer.name} has a different Jarvis version. Update Jarvis on both PCs.") from None
        except BadMessage as e:
            log.info("link: bad reply from %s (%s)", peer.name, e)
            raise LinkError(f"{peer.name} sent something I didn't understand.") from None
        except LinkError:
            raise
        except Exception as e:
            log.info("link: %s request failed (%s)", peer.name, type(e).__name__)
            raise Offline(f"{peer.name} stopped answering.") from None
        finally:
            try:
                await ws.close()
            except Exception:
                pass
        if rt == "error":
            code = rb["code"]
            if code == "not_paired":
                self.removed_by.add(peer.device_id)
                raise LinkError(f"{peer.name} removed this link. Pair again in Settings if you want it back.")
            if code == "version":
                raise LinkError(f"Update Jarvis on {peer.name} to use this.")
            if code == "not_allowed":
                raise LinkError(f"{peer.name} doesn't allow that from this PC (it's set in its Linked PCs settings).")
            if code == "muted":
                raise LinkError(f"{peer.name} has its microphone muted, so the message wasn't played.")
            if code == "rate_limited":
                raise LinkError(f"That's a lot of messages; {peer.name} asked me to slow down.")
            if parts and code == "busy":
                raise LinkError(f"{peer.name} just had one. Wait a few seconds and try again.")
            if parts and code == "unknown_type":
                raise LinkError(f"Update Jarvis on {peer.name} to use this.")
            if parts and code == "bad_message":
                raise LinkError(f"{peer.name} refused it because it didn't pass its safety checks.")
            raise LinkError(f"{peer.name} couldn't do that.")
        self.removed_by.discard(peer.device_id)
        self.store.update_seen(peer.device_id, host, port)
        self.online[peer.device_id] = True
        return rt, rb

    async def _send_parts(self, ws, t: str, body: dict, parts: dict[str, bytes]):
        for name, data in parts.items():
            await ws.send(make("bulk_begin", for_type=t, part=name, bytes=len(data),
                               sha256=hashlib.sha256(data).hexdigest()))
            rt, rb = await self._recv(ws)
            if rt != "ok":
                return rt, rb
            for i in range(0, len(data), CHUNK_BYTES):
                await ws.send(make("bulk_chunk", data=base64.b64encode(data[i:i + CHUNK_BYTES]).decode("ascii")))
        await ws.send(make(t, **body))
        return await self._recv(ws, BULK_TIMEOUT_S)

    async def _send_request(self, host, port, s: pairing.HostPairing):
        """Tell the PC at host:port that we want to link (it shows a popup). Returns its device id and name."""
        try:
            ws, _der = await self._open(host, port)
        except Exception as e:
            log.info("link: link target not reachable (%s)", type(e).__name__)
            raise LinkError("I couldn't reach that PC. Check Jarvis is running there with the link switched on, "
                            "and that Windows Firewall allows Jarvis on Private networks.") from None
        try:
            ht, hb = await self._recv(ws)
            if ht == "error":
                raise LinkError("That PC is busy. Wait a minute and try again.")
            if ht != "hello" or not _valid_id(hb["device_id"]):
                raise LinkError("That doesn't look like a Jarvis PC.")
            if hb["device_id"] == self.me.device_id:
                raise LinkError("That's this PC.")
            s.target_id = hb["device_id"]                     # before the popup shows: only that PC may use the code
            await ws.send(make("pair_request", device_id=self.me.device_id, name=self.name, port=self.port))
            t, b = await self._recv(ws)
            if t == "error":
                raise LinkError({
                    "busy": "Another PC is linking with that one right now. Try again in a minute.",
                    "not_now": "That PC said Not now. Try again in a minute.",
                    "bad_message": "That PC has an older Jarvis. Update Jarvis on both PCs.",
                }.get(b["code"], "That PC refused the link request."))
            if t != "ok":
                raise LinkError("Linking went wrong. Try again.")
            return hb["device_id"], safe_line(hb["name"], 40, "Jarvis PC")
        except VersionMismatch:
            raise LinkError("That PC has a different Jarvis version. Update Jarvis on both PCs.") from None
        except BadMessage:
            raise LinkError("That PC has an older Jarvis. Update Jarvis on both PCs.") from None
        except LinkError:
            raise
        except Exception:
            log.exception("link: link request failed")
            raise LinkError("Linking went wrong. Try again.") from None
        finally:
            try:
                await ws.close()
            except Exception:
                pass

    async def _pair_with(self, host, port, code, expect=None):
        try:
            ws, der = await self._open(host, port)
        except Exception as e:
            log.info("link: pairing target not reachable (%s)", type(e).__name__)
            raise LinkError("I couldn't reach that PC. Check Jarvis is running there with the link turned on, "
                            "and that Windows Firewall allows Jarvis on Private networks.") from None
        try:
            server_fp, server_pem = ident.fingerprint(der), ident.der_to_pem(der)
            ht, hb = await self._recv(ws)
            if ht == "error":
                raise LinkError("That PC is busy. Wait a minute and try again.")
            if ht != "hello" or not _valid_id(hb["device_id"]):
                raise LinkError("That doesn't look like a Jarvis PC.")
            if hb["device_id"] == self.me.device_id:
                raise LinkError("That's this PC.")
            if expect and hb["device_id"] != expect:
                raise LinkError("A different PC answered than the one that asked to link, so nothing was saved.")
            sp = pairing.spake(code)
            await ws.send(make("pair_start", device_id=self.me.device_id, name=self.name,
                               spake=base64.b64encode(sp.start()).decode("ascii"), cert=self.me.cert_pem,
                               port=self.port))
            t, b = await self._recv(ws, 20)
            if t == "error":
                raise LinkError({
                    "no_pairing": "That PC isn't showing a code any more (it ran out or was cancelled). "
                                  "Click Link on it again.",
                    "busy": "Another PC is pairing with it right now. Try again in a moment.",
                }.get(b["code"], "That PC refused to pair."))
            if t != "pair_reply":
                raise LinkError("Pairing went wrong. Try again with a new code.")
            key = sp.finish(base64.b64decode(b["spake"], validate=True))
            ids = (self.me.fingerprint, server_fp, self.me.device_id, hb["device_id"])
            await ws.send(make("pair_confirm", mac=pairing.confirm_mac(key, "client", *ids)))
            t, b = await self._recv(ws, 20)
            if t == "error" and b["code"] == "wrong_code":
                raise LinkError("That code didn't match. Check the code on the other PC (3 tries per code).")
            if t != "pair_done" or not hmac.compare_digest(b["mac"], pairing.confirm_mac(key, "server", *ids)):
                raise LinkError("Pairing failed a security check, so nothing was saved. Try again with a new code.")
        except VersionMismatch:
            raise LinkError("That PC has a different Jarvis version. Update Jarvis on both PCs.") from None
        except BadMessage:
            raise LinkError("Pairing went wrong. Try again with a new code.") from None
        except LinkError:
            raise
        except Exception:
            log.exception("link: pairing failed")
            raise LinkError("Pairing went wrong. Try again with a new code.") from None
        finally:
            try:
                await ws.close()
            except Exception:
                pass
        name = safe_line(hb["name"], 40, "Jarvis PC")
        self.store.add(Peer(hb["device_id"], name, server_fp, server_pem, host, port))
        self.removed_by.discard(hb["device_id"])
        self.online[hb["device_id"]] = True
        log.info("link: paired with %s", name)
        return name, pairing.check_phrase(self.me.fingerprint, server_fp)

    # ---------- plain (blocking) calls for the settings window and the voice tools ----------
    def _run(self, coro, timeout=TIMEOUT_S * 4):
        loop = self._loop
        if loop is None or not self.listening:
            coro.close()
            raise LinkError("The home network link is off on this PC (Settings > Linked PCs).")
        return asyncio.run_coroutine_threadsafe(coro, loop).result(timeout)

    def begin_pairing(self) -> str:
        if not self.listening:
            raise LinkError("Turn on the link first: tick the box at the top, then click Save. " + self.status)
        self._pairing = pairing.HostPairing()
        log.info("link: pairing code shown")
        return self._pairing.code

    def pairing_status(self) -> dict | None:
        s = self._pairing
        if not s:
            return None
        s.active()
        return {"state": s.state, "code": s.code, "seconds_left": s.seconds_left(), "tries_left": s.tries_left,
                "peer_name": s.peer_name, "phrase": s.phrase, "target_name": s.target_name}

    def request_link(self, address: str, name: str = "") -> str:
        """We clicked Link next to another PC: make a code, show it here, and pop up a box on that PC where
        its person types the code. Returns the code. Raises LinkError with a plain sentence."""
        if not self.listening:
            raise LinkError("Switch on the link at the top of this page first. " + self.status)
        host, port = split_address(address)
        s = pairing.HostPairing(target_name=safe_line(name, 40))
        self._pairing = s
        try:
            _dev, their_name = self._run(self._send_request(host, port, s))
        except BaseException:
            if self._pairing is s:
                self._pairing = None
            raise
        s.target_name = s.target_name or their_name
        log.info("link: asked %s to link; code shown", s.target_name)
        return s.code

    def incoming_request(self) -> dict | None:
        """The 'wants to link' popup: {'name', 'seconds_left'} while a request is waiting, else None."""
        r = self._incoming
        if not r or not r.active():
            return None
        return {"name": r.name, "seconds_left": max(0, int(r.expires - time.monotonic()))}

    def accept_request(self, code: str) -> str:
        """The person here typed the code the asking PC shows. Returns that PC's name once linked."""
        r = self._incoming
        if not r or not r.active():
            self._incoming = None
            raise LinkError("That request ran out. Click Link on the other PC again.")
        code = pairing.clean_code(code)
        if not code:
            raise LinkError("Type the 6-digit code shown on the other PC.")
        try:
            name, _phrase = self._run(self._pair_with(r.host, r.port, code, expect=r.device_id))
        except LinkError as e:
            if "any more" in str(e) or "different PC" in str(e):
                self._incoming = None
            raise
        self._incoming = None
        self._not_now.pop(r.device_id, None)
        return name

    def decline_request(self) -> None:
        """"Not now": close the popup, and that PC can't pop it up again for a minute."""
        r, self._incoming = self._incoming, None
        if r:
            self._not_now[r.device_id] = time.monotonic() + pairing.NOT_NOW_SECONDS
            log.info("link: link request from %s declined", r.name)

    def cancel_pairing(self) -> None:
        if self._pairing and self._pairing.state == "waiting":
            self._pairing.state = "cancelled"
        self._pairing = None

    def pair_with(self, address: str, code: str) -> tuple[str, str]:
        """Pair with the PC at `address` using the code it shows. Returns (its name, check phrase)."""
        code = pairing.clean_code(code)
        if not code:
            raise LinkError("Type the 6-digit code shown on the other PC.")
        host, port = split_address(address)
        return self._run(self._pair_with(host, port, code))

    def ping(self, device_id: str) -> bool | None:
        peer = self.store.get(device_id)
        if not peer:
            return False
        return self._run(self._ping(peer))

    def send(self, device_id: str, t: str, body: dict) -> tuple[str, dict]:
        peer = self.store.get(device_id)
        if not peer:
            raise LinkError("That PC isn't paired with this one.")
        return self._run(self._request(peer, t, body))

    def send_bulk(self, device_id: str, t: str, body: dict, parts: dict[str, bytes]) -> tuple[str, dict]:
        """Send a request with files (sent in pieces). Raises LinkError with a plain sentence."""
        peer = self.store.get(device_id)
        if not peer:
            raise LinkError("That PC isn't paired with this one.")
        if not parts or not all(parts.values()):
            raise ValueError("bulk parts must be non-empty")
        return self._run(self._request(peer, t, body, dict(parts)), timeout=BULK_TIMEOUT_S * 2 + TIMEOUT_S)

    def remove(self, device_id: str) -> None:
        self.store.remove(device_id)
        self.online.pop(device_id, None)
        self.removed_by.discard(device_id)

    def found(self) -> list[dict]:
        """PCs seen on the network that aren't paired yet."""
        if not self.discovery or not self.listening:
            return []
        paired = {p.device_id for p in self.store.all()}
        return [f for f in self.discovery.snapshot() if f["device_id"] not in paired]

    def peer_states(self) -> list[dict]:
        out = []
        for p in self.store.all():
            if p.device_id in self.removed_by:
                state = "removed this link"
            else:
                state = {True: "on", False: "off", None: "not sharing its status"}.get(
                    self.online.get(p.device_id, False), "off")
            out.append({"device_id": p.device_id, "name": p.name, "state": state, "peer": p})
        return out
