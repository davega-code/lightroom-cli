from __future__ import annotations

import ssl
import threading
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

_SUCCESS_PAGE = (
    b"<html><body><h2>Login complete.</h2>"
    b"<p>You can close this tab and return to the terminal.</p></body></html>"
)


@dataclass
class CallbackResult:
    code: str | None
    error: str | None
    error_description: str | None
    state: str | None


def parse_callback_query(query: str) -> CallbackResult:
    q = parse_qs(query)
    first = lambda key: q[key][0] if key in q else None
    return CallbackResult(
        code=first("code"),
        error=first("error"),
        error_description=first("error_description"),
        state=first("state"),
    )


class LoopbackServer:
    def __init__(
        self,
        host: str,
        port: int,
        callback_path: str,
        certfile: Path | None = None,
        keyfile: Path | None = None,
    ) -> None:
        self._callback_path = callback_path
        self._result: CallbackResult | None = None
        self._event = threading.Event()
        server = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802
                parsed = urlparse(self.path)
                if parsed.path != server._callback_path:
                    self.send_response(404)
                    self.end_headers()
                    return
                server._result = parse_callback_query(parsed.query)
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                self.wfile.write(_SUCCESS_PAGE)
                server._event.set()

            def log_message(self, *args) -> None:  # silence stderr logging
                pass

        self._httpd = HTTPServer((host, port), Handler)
        if certfile is not None and keyfile is not None:
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.load_cert_chain(certfile=str(certfile), keyfile=str(keyfile))
            self._httpd.socket = ctx.wrap_socket(
                self._httpd.socket, server_side=True
            )

    @property
    def port(self) -> int:
        return self._httpd.server_address[1]

    def wait_for_code(self, timeout: float) -> CallbackResult:
        thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        thread.start()
        got = self._event.wait(timeout)
        self._httpd.shutdown()
        thread.join(timeout=5)
        if not got or self._result is None:
            raise TimeoutError("Timed out waiting for the OAuth redirect.")
        return self._result

    def __enter__(self) -> "LoopbackServer":
        return self

    def __exit__(self, *exc) -> None:
        self._httpd.server_close()
