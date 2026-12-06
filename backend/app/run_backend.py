from __future__ import annotations

import argparse

import uvicorn

from app.config import get_settings
from app.main import app


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Infinity AI as one loopback-only Uvicorn worker")
    parser.add_argument("--port", type=int, default=None)
    parser.add_argument("--log-config", default=None)
    args = parser.parse_args()
    settings = get_settings()
    server = uvicorn.Server(uvicorn.Config(
        app,
        host="127.0.0.1",
        port=args.port or settings.api_port,
        workers=1,
        reload=False,
        access_log=False,
        log_config=args.log_config,
        timeout_graceful_shutdown=20,
        timeout_keep_alive=5,
    ))
    app.state.request_shutdown = lambda: setattr(server, "should_exit", True)
    server.run()


if __name__ == "__main__":
    main()
