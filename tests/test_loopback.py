import threading
import time
from urllib.request import urlopen

from lightroom_cli.auth import loopback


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
