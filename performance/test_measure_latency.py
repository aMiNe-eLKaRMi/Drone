"""Latency measurement against a small local server."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from measure_latency import measure, summary


@pytest.fixture
def service():
    class Handler(BaseHTTPRequestHandler):
        status = 200

        def do_POST(self):
            photo = self.rfile.read(int(self.headers["Content-Length"]))
            assert b'name="file"' in photo
            assert self.headers["X-API-Key"] == "key"
            content = json.dumps({"inference_ms": 12.0}).encode()
            self.send_response(type(self).status)
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        def log_message(self, *args):
            """Keep the test output readable."""

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}", Handler
    server.shutdown()


def test_summary_uses_the_same_p95_as_jmeter():
    assert summary([float(x) for x in range(1, 21)]) == {
        "mean_ms": 10.5,
        "p95_ms": 19.0,
    }


def test_request_and_model_are_separated(service):
    url, _ = service
    result = measure(url, 3, "key")
    assert result["requests"] == 3
    assert result["model"] == {"mean_ms": 12.0, "p95_ms": 12.0}
    assert result["request"]["p95_ms"] > 0


def test_an_error_is_not_a_measure(service):
    url, handler = service
    handler.status = 500
    with pytest.raises(RuntimeError, match="500"):
        measure(url, 1, "key")


def test_the_key_never_leaves_without_encryption():
    with pytest.raises(ValueError, match="HTTPS"):
        measure("http://example.org", 1, "key")
