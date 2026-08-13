import socket

from app.desktop import find_free_port, run_desktop


class FakeWebview:
    def __init__(self):
        self.created_url = ""
        self.started = False

    def create_window(self, _title, url, **_options):
        self.created_url = url

    def start(self):
        self.started = True


class FakeServer:
    def __init__(self):
        self.started = False
        self.stopped = False

    def start_and_wait(self, _health_url):
        self.started = True

    def stop(self):
        self.stopped = True


def test_find_free_port_returns_bindable_loopback_port():
    port = find_free_port()

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", port))


def test_desktop_stops_server_when_window_closes():
    webview = FakeWebview()
    server = FakeServer()

    run_desktop(
        webview_module=webview,
        server_factory=lambda *_args: server,
    )

    assert webview.created_url.startswith("http://127.0.0.1:")
    assert webview.started
    assert server.started
    assert server.stopped
