import socket
from threading import Thread
import time
from typing import Any, Callable
from urllib.request import urlopen

import uvicorn


def find_free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


class DesktopServer:
    def __init__(self, application: Any, host: str, port: int):
        config = uvicorn.Config(
            application,
            host=host,
            port=port,
            log_config=None,
            access_log=False,
        )
        self.server = uvicorn.Server(config)
        self.thread = Thread(target=self.server.run, daemon=True)

    def start_and_wait(self, health_url: str, timeout: float = 15.0) -> None:
        self.thread.start()
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if not self.thread.is_alive():
                raise RuntimeError("VIDPARSE service stopped during startup")
            try:
                with urlopen(health_url, timeout=0.5) as response:
                    if response.status == 200:
                        return
            except OSError:
                time.sleep(0.1)
        self.stop()
        raise RuntimeError("VIDPARSE service did not become ready")

    def stop(self) -> None:
        self.server.should_exit = True
        if self.thread.is_alive():
            self.thread.join(timeout=5)


def run_desktop(
    webview_module: Any | None = None,
    server_factory: Callable[[Any, str, int], Any] = DesktopServer,
) -> None:
    if webview_module is None:
        try:
            import webview as webview_module
        except ImportError as exc:
            raise RuntimeError(
                "Desktop dependencies are missing. Install with: pip install -e .[desktop]"
            ) from exc

    from app.main import create_app

    port = find_free_port()
    server = server_factory(create_app(), "127.0.0.1", port)
    url = f"http://127.0.0.1:{port}"
    server.start_and_wait(f"{url}/health")
    if hasattr(webview_module, "settings"):
        webview_module.settings["ALLOW_DOWNLOADS"] = True
    webview_module.create_window(
        "VIDPARSE",
        url,
        width=1180,
        height=780,
        min_size=(900, 640),
    )
    try:
        webview_module.start()
    finally:
        server.stop()


def main() -> None:
    run_desktop()


if __name__ == "__main__":
    main()
