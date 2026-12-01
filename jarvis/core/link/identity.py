"""This PC's link identity: a random device id plus its own self-signed certificate and private key.

Files in %APPDATA%/Jarvis/link/: identity.json (device id), cert.pem (public), key.pem (private key,
encrypted). The password for key.pem lives in Windows Credential Manager (keyring), so the key is never
readable from the disk alone. If either is lost, a new identity is made and PCs must pair again (on
purpose: a new key could be a different machine).
"""
import base64
import datetime as dt
import hashlib
import json
import logging
import secrets as pysecrets
from dataclasses import dataclass

from .. import paths

log = logging.getLogger(__name__)

KEYRING_SERVICE = "Jarvis"
KEYRING_USER = "link_key_password"


def fingerprint(cert_pem_or_der) -> str:
    """sha256 of the certificate's DER bytes, as hex."""
    from cryptography import x509
    data = cert_pem_or_der
    if isinstance(data, str):
        data = data.encode("ascii")
    if data.lstrip().startswith(b"-----BEGIN"):
        data = x509.load_pem_x509_certificate(data).public_bytes(_der())
    return hashlib.sha256(data).hexdigest()


def der_to_pem(der: bytes) -> str:
    from cryptography import x509
    from cryptography.hazmat.primitives import serialization
    return x509.load_der_x509_certificate(der).public_bytes(serialization.Encoding.PEM).decode("ascii")


def clean_pem(cert_pem: str) -> str:
    """Parse a certificate a peer sent and write it out again (refuses anything that isn't one)."""
    from cryptography import x509
    from cryptography.hazmat.primitives import serialization
    cert = x509.load_pem_x509_certificate(cert_pem.encode("ascii"))
    return cert.public_bytes(serialization.Encoding.PEM).decode("ascii")


def _der():
    from cryptography.hazmat.primitives import serialization
    return serialization.Encoding.DER


def verify(cert_pem: str, signature_b64: str, data: bytes) -> bool:
    """True if `signature_b64` is the owner of cert_pem signing `data`."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    try:
        key = x509.load_pem_x509_certificate(cert_pem.encode("ascii")).public_key()
        key.verify(base64.b64decode(signature_b64, validate=True), data, ec.ECDSA(hashes.SHA256()))
        return True
    except Exception:
        return False


@dataclass
class Identity:
    device_id: str
    cert_pem: str
    cert_path: str
    key_path: str
    _password: bytes
    _key: object

    @property
    def fingerprint(self) -> str:
        return fingerprint(self.cert_pem)

    def sign(self, data: bytes) -> str:
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import ec
        return base64.b64encode(self._key.sign(data, ec.ECDSA(hashes.SHA256()))).decode("ascii")

    def server_ssl(self):
        import ssl
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.minimum_version = ssl.TLSVersion.TLSv1_3
        ctx.load_cert_chain(self.cert_path, self.key_path, password=self._password)
        return ctx

    @staticmethod
    def client_ssl():
        """No certificate authority: the server's certificate is checked against the pinned
        fingerprint right after connecting (transport.py), which is stricter than a CA."""
        import ssl
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.minimum_version = ssl.TLSVersion.TLSv1_3
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        return ctx


def _keyring():
    import keyring
    return keyring


def load_or_create(folder=None, kr=None) -> Identity:
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID

    folder = folder or paths.sub("link")
    cert_p, key_p, id_p = folder / "cert.pem", folder / "key.pem", folder / "identity.json"
    kr = kr or _keyring()
    try:
        pw = kr.get_password(KEYRING_SERVICE, KEYRING_USER)
    except Exception:
        log.exception("keyring unavailable")
        pw = None
    if pw and cert_p.exists() and key_p.exists() and id_p.exists():
        try:
            key = serialization.load_pem_private_key(key_p.read_bytes(), password=pw.encode("ascii"))
            device_id = json.loads(id_p.read_text(encoding="utf-8"))["device_id"]
            return Identity(device_id, cert_p.read_text(encoding="ascii"), str(cert_p), str(key_p),
                            pw.encode("ascii"), key)
        except Exception:
            log.exception("link identity unreadable; making a new one (paired PCs must pair again)")
    elif cert_p.exists():
        log.warning("link key password missing from Credential Manager; making a new identity")

    pw = pysecrets.token_urlsafe(32)
    key = ec.generate_private_key(ec.SECP256R1())
    device_id = pysecrets.token_hex(16)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, f"jarvis-{device_id}")])
    now = dt.datetime.now(dt.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - dt.timedelta(days=1)).not_valid_after(now + dt.timedelta(days=365 * 30))
            .sign(key, hashes.SHA256()))
    key_pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                serialization.BestAvailableEncryption(pw.encode("ascii")))
    kr.set_password(KEYRING_SERVICE, KEYRING_USER, pw)
    key_p.write_bytes(key_pem)
    cert_pem = cert.public_bytes(serialization.Encoding.PEM).decode("ascii")
    cert_p.write_text(cert_pem, encoding="ascii")
    id_p.write_text(json.dumps({"device_id": device_id}), encoding="utf-8")
    log.info("made a new link identity")
    return Identity(device_id, cert_pem, str(cert_p), str(key_p), pw.encode("ascii"), key)
