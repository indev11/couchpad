"""HTTPS on the home network: a certificate authority of this PC's own, which each phone installs once.

The authority can only vouch for local names and private addresses (name constraints), so a phone that trusts it
does not trust this PC for any website on the internet.
"""
import datetime as dt
import ipaddress
import os
import ssl
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

CA_CERT, CA_KEY, CERT, KEY = "ca.pem", "ca.key", "server.pem", "server.key"
PRIVATE = ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10", "169.254.0.0/16", "127.0.0.0/8")
CA_DAYS, LEAF_DAYS, RENEW_DAYS = 3650, 800, 30  # iOS refuses server certificates valid for more than 825 days
PEM = serialization.Encoding.PEM


def _write(path: Path, data: bytes) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    os.replace(tmp, path)


def _key(path: Path):
    key = ec.generate_private_key(ec.SECP256R1())
    _write(path, key.private_bytes(PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    return key


def _name(text: str) -> x509.Name:
    return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, text[:64])])


def _builder(subject, issuer, public_key, days: int, now: dt.datetime):
    return (x509.CertificateBuilder().subject_name(subject).issuer_name(issuer).public_key(public_key)
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - dt.timedelta(days=1)).not_valid_after(now + dt.timedelta(days=days)))


def _usage(**on):
    names = ("digital_signature", "content_commitment", "key_encipherment", "data_encipherment", "key_agreement",
             "key_cert_sign", "crl_sign", "encipher_only", "decipher_only")
    return x509.KeyUsage(**{n: on.get(n, False) for n in names})


def _authority(folder: Path, host: str, now: dt.datetime):
    """The stored authority, or a new one. Phones must install a new one again."""
    try:
        cert = x509.load_pem_x509_certificate((folder / CA_CERT).read_bytes())
        key = serialization.load_pem_private_key((folder / CA_KEY).read_bytes(), None)
        if cert.not_valid_after_utc - now > dt.timedelta(days=LEAF_DAYS):
            return cert, key, False
    except (OSError, ValueError):
        pass
    key = _key(folder / CA_KEY)
    who = _name(f"Couchpad on {host}")
    allowed = [x509.DNSName("local"), x509.DNSName("localhost")]
    allowed += [x509.IPAddress(ipaddress.ip_network(n)) for n in PRIVATE]
    cert = (_builder(who, who, key.public_key(), CA_DAYS, now)
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .add_extension(_usage(key_cert_sign=True, crl_sign=True), critical=True)
            .add_extension(x509.NameConstraints(permitted_subtrees=allowed, excluded_subtrees=None), critical=True)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
            .sign(key, hashes.SHA256()))
    _write(folder / CA_CERT, cert.public_bytes(PEM))
    return cert, key, True


def _private(ip: str) -> bool:
    return any(ipaddress.ip_address(ip) in ipaddress.ip_network(n) for n in PRIVATE)


def ensure(folder: Path, host: str, ips: list[str], now: dt.datetime | None = None) -> bool:
    """Make sure the server certificate covers <host>.local and these addresses. True when it was (re)issued."""
    now = now or dt.datetime.now(dt.timezone.utc)
    folder.mkdir(parents=True, exist_ok=True)
    host = host.split(".")[0] or "localhost"
    names = [f"{host}.local", "localhost"] if host != "localhost" else ["localhost"]
    addresses = sorted({ip for ip in [*ips, "127.0.0.1"] if _private(ip)})
    wanted = {*names, *addresses}
    ca, ca_key, new_ca = _authority(folder, host, now)
    try:
        leaf = x509.load_pem_x509_certificate((folder / CERT).read_bytes())
        san = leaf.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        have = {*san.get_values_for_type(x509.DNSName), *map(str, san.get_values_for_type(x509.IPAddress))}
        if not new_ca and wanted <= have and (folder / KEY).exists() and \
                leaf.not_valid_after_utc - now > dt.timedelta(days=RENEW_DAYS):
            return False
    except (OSError, ValueError, x509.ExtensionNotFound):
        pass
    key = _key(folder / KEY)
    cert = (_builder(_name(names[0]), ca.subject, key.public_key(), LEAF_DAYS, now)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(_usage(digital_signature=True), critical=True)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .add_extension(x509.SubjectAlternativeName(
                [x509.DNSName(n) for n in names] + [x509.IPAddress(ipaddress.ip_address(a)) for a in addresses]),
                critical=False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca.public_key()), critical=False)
            .sign(ca_key, hashes.SHA256()))
    _write(folder / CERT, cert.public_bytes(PEM))
    return True


def ca_der(folder: Path) -> bytes:
    cert = x509.load_pem_x509_certificate((folder / CA_CERT).read_bytes())
    return cert.public_bytes(serialization.Encoding.DER)


def fingerprint(folder: Path) -> str:
    """SHA-256 of the authority, as iPhone and Android show it in the certificate's details."""
    cert = x509.load_pem_x509_certificate((folder / CA_CERT).read_bytes())
    return cert.fingerprint(hashes.SHA256()).hex(" ").upper()


def context(folder: Path) -> ssl.SSLContext:
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(folder / CERT, folder / KEY)
    return ctx
