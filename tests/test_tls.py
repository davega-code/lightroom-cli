import ssl

from cryptography import x509

from auth import tls


def test_ensure_localhost_cert_creates_files(tmp_path):
    certfile, keyfile = tls.ensure_localhost_cert(tmp_path)
    assert certfile.exists()
    assert keyfile.exists()
    # The cert is a valid X.509 certificate for localhost.
    cert = x509.load_pem_x509_certificate(certfile.read_bytes())
    sans = cert.extensions.get_extension_for_class(
        x509.SubjectAlternativeName
    ).value.get_values_for_type(x509.DNSName)
    assert "localhost" in sans


def test_ensure_localhost_cert_is_idempotent(tmp_path):
    certfile1, keyfile1 = tls.ensure_localhost_cert(tmp_path)
    first_bytes = certfile1.read_bytes()
    # Second call reuses the existing cert rather than regenerating it.
    certfile2, keyfile2 = tls.ensure_localhost_cert(tmp_path)
    assert certfile2 == certfile1
    assert keyfile2 == keyfile1
    assert certfile2.read_bytes() == first_bytes


def test_generated_cert_loads_into_ssl_context(tmp_path):
    certfile, keyfile = tls.ensure_localhost_cert(tmp_path)
    # A real server-side SSL context can load the pair without error.
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(certfile=str(certfile), keyfile=str(keyfile))
