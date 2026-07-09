import ssl
import threading
import time
from urllib.request import urlopen

from auth import loopback, tls


def test_parse_callback_query_success():
    result = loopback.parse_callback_query("code=ABC&state=xyz")
    assert result.code == "ABC"
    assert result.state == "xyz"
    assert result.error is None


def test_parse_callback_query_error():
    result = loopback.parse_callback_query(
        "error=access_denied&error_description=User+said+no"
    )
    assert result.code is None
    assert result.error == "access_denied"
    assert result.error_description == "User said no"


def test_server_captures_code_end_to_end():
    with loopback.LoopbackServer("localhost", 0, "/callback") as server:
        result_box = {}

        def run():
            result_box["result"] = server.wait_for_code(timeout=5)

        t = threading.Thread(target=run)
        t.start()
        time.sleep(0.1)
        with urlopen(f"http://localhost:{server.port}/callback?code=HELLO&state=s1") as resp:
            body = resp.read().decode()
        t.join(timeout=5)

    assert "close" in body.lower()
    assert result_box["result"].code == "HELLO"
    assert result_box["result"].state == "s1"


def test_https_server_captures_code_end_to_end(tmp_path):
    certfile, keyfile = tls.ensure_localhost_cert(tmp_path)
    with loopback.LoopbackServer(
        "localhost", 0, "/callback", certfile=certfile, keyfile=keyfile
    ) as server:
        result_box = {}

        def run():
            result_box["result"] = server.wait_for_code(timeout=5)

        t = threading.Thread(target=run)
        t.start()
        time.sleep(0.1)
        # Trust our self-signed cert for the client side of this test.
        ctx = ssl.create_default_context(cafile=str(certfile))
        with urlopen(
            f"https://localhost:{server.port}/callback?code=SECURE&state=s2",
            context=ctx,
        ) as resp:
            body = resp.read().decode()
        t.join(timeout=5)

    assert "close" in body.lower()
    assert result_box["result"].code == "SECURE"
    assert result_box["result"].state == "s2"
