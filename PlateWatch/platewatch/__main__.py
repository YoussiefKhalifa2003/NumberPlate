"""Start PlateWatch: python -m platewatch  (or PlateWatch.exe once packaged)."""

from __future__ import annotations

import argparse
import json
import logging
import socket
import sys
import threading
import time
import urllib.request
import webbrowser
from logging.handlers import RotatingFileHandler

from . import __version__, paths

DEFAULT_PORT = 8790


def _port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


_LOCAL = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # never through a proxy set on the machine


def _platewatch_running(port: int) -> bool:
    try:
        with _LOCAL.open(f"http://127.0.0.1:{port}/api/health", timeout=2) as resp:
            return json.loads(resp.read().decode("utf-8")).get("app") == "PlateWatch"
    except Exception:
        return False


def _open_when_ready(url: str, port: int) -> None:
    for _ in range(60):
        if _platewatch_running(port):
            webbrowser.open(url)
            return
        time.sleep(0.5)


def _logging() -> None:
    root = logging.getLogger("platewatch")
    root.setLevel(logging.INFO)
    handler = RotatingFileHandler(paths.log_path(), maxBytes=2_000_000, backupCount=3, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root.addHandler(handler)
    if sys.stderr:
        console = logging.StreamHandler()
        console.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
        root.addHandler(console)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="platewatch", description="Agents that watch Abu Dhabi number plate listings.")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--no-browser", action="store_true", help="do not open the browser")
    parser.add_argument("--no-agents", action="store_true", help="serve the page without starting the agents")
    args = parser.parse_args(argv)

    url = f"http://127.0.0.1:{args.port}/"
    if not _port_free(args.port):
        if _platewatch_running(args.port):
            print(f"PlateWatch is already running at {url}")
            if not args.no_browser:
                webbrowser.open(url)
            return 0
        print(f"Port {args.port} is in use by another program. Try: --port {args.port + 1}")
        return 1

    _logging()
    import uvicorn

    from .manager import Manager
    from .server import create_app

    app = create_app(Manager(start_agents=not args.no_agents), port=args.port)
    print(f"PlateWatch {__version__} · {url}  (data: {paths.data_dir()})")
    if not args.no_browser:
        threading.Thread(target=_open_when_ready, args=(url, args.port), daemon=True).start()
    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning", access_log=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
