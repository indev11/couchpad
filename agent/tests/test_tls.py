import datetime as dt
import json
import ssl

from cryptography import x509

from pcremote import server, tls
from pcremote.auth import DeviceStore, PairingState
from pcremote.config import Config


def leaf(folder):
    cert = x509.load_pem_x509_certificate((folder / tls.CERT).read_bytes())
    san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    return cert, {*san.get_values_for_type(x509.DNSName), *map(str, san.get_values_for_type(x509.IPAddress))}


def test_certificate_covers_the_pc_and_is_reissued_only_when_needed(tmp_path):
    assert tls.ensure(tmp_path, "mypc", ["192.168.1.5", "8.8.8.8"]) is True
    cert, names = leaf(tmp_path)
    assert names == {"mypc.local", "localhost", "192.168.1.5", "127.0.0.1"}  # never a public address
    assert (cert.not_valid_after_utc - cert.not_valid_before_utc).days <= 825
    authority = tls.fingerprint(tmp_path)
    assert tls.ensure(tmp_path, "mypc", ["192.168.1.5"]) is False
    assert tls.ensure(tmp_path, "mypc", ["10.0.0.7"]) is True  # moved: new certificate, same authority
    assert tls.fingerprint(tmp_path) == authority
    later = dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=tls.LEAF_DAYS - 5)
    assert tls.ensure(tmp_path, "mypc", ["10.0.0.7"], now=later) is True


def test_the_authority_cannot_vouch_for_the_internet(tmp_path):
    tls.ensure(tmp_path, "mypc", ["192.168.1.5"])
    ca = x509.load_der_x509_certificate(tls.ca_der(tmp_path))
    limits = ca.extensions.get_extension_for_class(x509.NameConstraints)
    assert limits.critical and limits.value.excluded_subtrees is None
    dns = {n.value for n in limits.value.permitted_subtrees if isinstance(n, x509.DNSName)}
    assert dns == {"local", "localhost"}


async def test_https_handshake_pairing_and_compulsory_encryption(aiohttp_server, aiohttp_client, tmp_path):
    certs = tmp_path / "tls"
    tls.ensure(certs, "mypc", [])
    web_dir = tmp_path / "web"
    web_dir.mkdir()
    (web_dir / "index.html").write_text("app")
    (web_dir / "setup.html").write_text("__URL__ __FINGERPRINT__")
    cfg, pairing, store = Config(), PairingState(), DeviceStore(tmp_path / "d.json")
    old = store.add("paired before")
    build = lambda: server.make_app(cfg, object(), store, pairing, web_dir, certs=certs, keep_awake=lambda on: None,
                                    local=lambda ip: False)  # the test's own connection counts as a phone's
    trusted = ssl.create_default_context(cadata=tls.ca_der(certs))  # verifies the chain, name and constraints
    secure = await aiohttp_client(await aiohttp_server(build(), ssl=tls.context(certs)))
    plain = await aiohttp_client(build())

    async def hello(client, message, **kw):
        ws = await client.ws_connect("/ws", **kw)
        await ws.send_json(message)
        return await ws.receive_json()

    reply = await hello(secure, {"t": "pair", "pin": pairing.pin, "name": "p"}, ssl=trusted)
    assert reply["t"] == "ok" and store.verify(reply["token"]).tls

    cfg.require_secure = True
    assert (await plain.get("/", allow_redirects=False)).headers["Location"] == "/setup"
    assert (await plain.get("/app.js")).status == 403
    assert (await plain.get("/ws")).status == 403
    assert "https://127.0.0.1:8766/" in await (await plain.get("/setup")).text()
    assert (await plain.get("/couchpad-ca.cer")).status == 200
    assert (await hello(secure, {"t": "hello", "token": old}, ssl=trusted))["t"] == "err"  # seen in the clear before
    assert (await hello(secure, {"t": "hello", "token": reply["token"]}, ssl=trusted))["t"] == "ok"
