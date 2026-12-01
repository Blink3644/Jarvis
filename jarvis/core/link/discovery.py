"""Finding other Jarvis PCs on the home network, and the "private networks only" rule.

- private_local_ips(): this PC's IPv4 addresses on networks Windows calls Private (or Domain). Jarvis
  listens and announces only on those, so on café/school/hotel Wi-Fi (Public) nothing is open.
  Checked with Get-NetConnectionProfile (NetworkCategory: Public | Private | DomainAuthenticated,
  Microsoft Learn, checked 2026-12-01) joined to Get-NetIPAddress by interface index.
- is_private_address(): connections from anything outside home-network address ranges are refused.
- Discovery: mDNS/DNS-SD announce + browse of _jarvis._tcp.local. with the `zeroconf` package
  (0.154.0, API checked 2026-12-01). The announcement carries only a random device id, the PC's
  display name, the port and the protocol version. Being found grants nothing; only pairing does.
"""
import ipaddress
import logging
import socket
import subprocess
import sys
import threading

from ..safe_text import safe_line
from .messages import VERSION

log = logging.getLogger(__name__)

SERVICE = "_jarvis._tcp.local."
_PRIVATE_NETS = [ipaddress.ip_network(n) for n in (
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16", "127.0.0.0/8",
    "fe80::/10", "fc00::/7", "::1/128")]

_PS = ("Get-NetConnectionProfile | ForEach-Object { $c = $_.NetworkCategory; "
       "Get-NetIPAddress -InterfaceIndex $_.InterfaceIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue | "
       "ForEach-Object { \"$($_.IPAddress)|$c\" } }")


def is_private_address(ip: str) -> bool:
    try:
        a = ipaddress.ip_address(str(ip).split("%")[0])
    except ValueError:
        return False
    if a.version == 6 and a.ipv4_mapped:
        a = a.ipv4_mapped
    return any(a in n for n in _PRIVATE_NETS)


def parse_profiles(text: str) -> tuple[set[str], set[str]]:
    """Lines 'ip|Category' -> (IPs on Private/Domain networks, IPs on Public networks)."""
    private, public = set(), set()
    for line in (text or "").splitlines():
        ip, _, cat = line.strip().partition("|")
        cat = cat.strip().lower()
        if not ip or not is_private_address(ip) or ip.startswith("127."):
            continue
        if cat in ("private", "domainauthenticated"):
            private.add(ip)
        elif cat:
            public.add(ip)
    return private, public


def private_local_ips() -> tuple[set[str], str]:
    """(addresses to listen on, plain reason when there are none)."""
    if sys.platform != "win32":
        return set(), "This only works on Windows."
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", _PS],
                             capture_output=True, text=True, timeout=20,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    except Exception:
        log.exception("network profile check failed")
        return set(), "Couldn't check whether this network is private. Details are in the log."
    private, public = parse_profiles(out)
    if private:
        return private, ""
    if public:
        return set(), ("This PC's network is set to Public, so the link is off. If this is your home "
                       "network, set it to Private in Windows Settings > Network & internet.")
    return set(), "No home network connection found."


class Discovery:
    """Announces this PC and keeps a list of other Jarvis PCs seen on the network (device id -> info)."""

    def __init__(self):
        self.found: dict[str, dict] = {}
        self._zc = None
        self._info = None
        self._browser = None
        self._lock = threading.Lock()
        self.my_id = ""

    def start(self, ips, port: int, device_id: str, name: str) -> None:
        from zeroconf import IPVersion, ServiceBrowser, ServiceInfo, Zeroconf
        self.stop()
        self.my_id = device_id
        ips = sorted(ips)
        zc = Zeroconf(interfaces=ips, ip_version=IPVersion.V4Only)
        info = ServiceInfo(SERVICE, f"{device_id}.{SERVICE}", port=port,
                           addresses=[socket.inet_aton(ip) for ip in ips],
                           properties={"id": device_id, "name": name[:60], "v": str(VERSION)},
                           server=f"jarvis-{device_id}.local.")
        zc.register_service(info, allow_name_change=True)
        self._zc, self._info = zc, info
        self._browser = ServiceBrowser(zc, SERVICE, handlers=[self._changed])

    def _changed(self, zeroconf, service_type, name, state_change):
        from zeroconf import ServiceStateChange
        if state_change is ServiceStateChange.Removed:
            with self._lock:
                for k, v in list(self.found.items()):
                    if v.get("service") == name:
                        del self.found[k]
            return
        # get_service_info blocks, so not on zeroconf's own thread
        threading.Thread(target=self._resolve, args=(zeroconf, service_type, name), daemon=True).start()

    def _resolve(self, zc, service_type, name):
        try:
            info = zc.get_service_info(service_type, name, timeout=3000)
        except Exception:
            log.debug("mDNS lookup failed", exc_info=True)
            return
        if info is None:
            return
        props = {(k.decode("utf-8", "replace") if isinstance(k, bytes) else str(k)):
                 (v.decode("utf-8", "replace") if isinstance(v, bytes) else str(v or ""))
                 for k, v in (info.properties or {}).items()}
        dev = props.get("id", "")
        if not dev or dev == self.my_id or len(dev) > 64 or not dev.isalnum():
            return
        addrs = [a for a in info.parsed_addresses() if is_private_address(a) and ":" not in a]
        if not addrs or not info.port:
            return
        with self._lock:
            self.found[dev] = {"device_id": dev, "name": safe_line(props.get("name"), 40, "Jarvis PC"),
                               "address": addrs[0], "port": int(info.port), "service": name,
                               "version": props.get("v", "")}

    def snapshot(self) -> list[dict]:
        with self._lock:
            return [dict(v) for v in self.found.values()]

    def stop(self) -> None:
        zc, self._zc = self._zc, None
        if zc:
            try:
                if self._info:
                    zc.unregister_service(self._info)
            except Exception:
                pass
            try:
                zc.close()
            except Exception:
                log.debug("zeroconf close failed", exc_info=True)
        self._info = self._browser = None
        with self._lock:
            self.found.clear()
