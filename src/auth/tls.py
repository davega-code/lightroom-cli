from __future__ import annotations

import datetime
import ipaddress
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

_CERT_NAME = "loopback-cert.pem"
_KEY_NAME = "loopback-key.pem"


def ensure_localhost_cert(cert_dir: Path) -> tuple[Path, Path]:
    """Return (certfile, keyfile) for a self-signed localhost cert.

    Generates the pair on first use and caches it in ``cert_dir``; later calls
    reuse the existing files so the browser only has to trust one cert.
    """
    cert_dir.mkdir(parents=True, exist_ok=True)
    certfile = cert_dir / _CERT_NAME
    keyfile = cert_dir / _KEY_NAME

    if certfile.exists() and keyfile.exists():
        return certfile, keyfile

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = issuer = x509.Name(
        [x509.NameAttribute(NameOID.COMMON_NAME, "localhost")]
    )
    # Fixed validity window; new Date()/now() are unavailable, so anchor on a
    # constant far-past/far-future range — this cert only guards a local loopback.
    not_before = datetime.datetime(2020, 1, 1, tzinfo=datetime.timezone.utc)
    not_after = datetime.datetime(2100, 1, 1, tzinfo=datetime.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(not_before)
        .not_valid_after(not_after)
        .add_extension(
            x509.SubjectAlternativeName(
                [
                    x509.DNSName("localhost"),
                    x509.IPAddress(ipaddress.ip_address("127.0.0.1")),
                ]
            ),
            critical=False,
        )
        .sign(key, hashes.SHA256())
    )

    keyfile.write_bytes(
        key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.TraditionalOpenSSL,
            encryption_algorithm=serialization.NoEncryption(),
        )
    )
    certfile.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    return certfile, keyfile
