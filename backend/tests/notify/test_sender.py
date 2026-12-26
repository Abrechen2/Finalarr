"""AppriseSender against a real local HTTP endpoint (json:// preset)."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
import requests

from finalarr.notify.sender import AppriseSender, SendError


@pytest.fixture
def endpoint():
    received = []
    state = {"status": 200}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            received.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(state["status"])
            self.end_headers()

        def log_message(self, *_args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"json://127.0.0.1:{server.server_port}/hook", received, state
    server.shutdown()


def test_sends_title_and_html_body(endpoint):
    url, received, _ = endpoint
    AppriseSender().send(url, "<b>Slime</b> komplett")
    assert received[0]["title"] == "Finalarr"
    assert "Slime" in received[0]["message"]


def test_http_error_becomes_a_send_error(endpoint):
    url, _, state = endpoint
    state["status"] = 500
    with pytest.raises(SendError):
        AppriseSender().send(url, "x")


def test_unusable_url_is_a_send_error():
    with pytest.raises(SendError, match="not accepted"):
        AppriseSender().send("nonsense://x", "x")


MULTILINE = "<b>Komplett (2)</b>\n• A\n• B\n\n<b>News</b>\n• C"


def test_services_that_take_html_get_the_body_unchanged(endpoint):
    url, received, _ = endpoint
    AppriseSender().send(url, MULTILINE)
    assert received[0]["message"] == MULTILINE


def test_line_breaks_survive_the_conversion_to_plain_text(monkeypatch):
    posted = []

    def post(_self, method, url, **kwargs):
        posted.append(json.loads(kwargs["data"]))
        response = requests.Response()
        response.status_code = 204
        return response

    monkeypatch.setattr(requests.Session, "request", post)
    AppriseSender().send(f"discord://{'1' * 18}/{'a' * 68}", MULTILINE)
    assert posted[0]["content"].endswith("Komplett (2)\n• A\n• B\n\nNews\n• C")
