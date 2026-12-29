#!/usr/bin/env python3
"""Launch the local Studio from any working directory."""
import argparse
import json
import re
import socket
import webbrowser
import threading
import os
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", action="store_true")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--store", type=Path, help="Private Studio write store outside the checkout")
    parser.add_argument("--evidence", action="append", default=[], metavar="LABEL=PATH",
                        help="Register an existing campaign, journal or report directory read-only")
    args = parser.parse_args()
    if args.store is not None:
        os.environ["MRUBYC_STUDIO_STORE"] = str(args.store.resolve())
    registered = {}
    for item in args.evidence:
        label, separator, path = item.partition("=")
        if not separator or not re.fullmatch(r"[a-zA-Z0-9_-]{1,40}", label) or label in registered:
            parser.error("Each evidence entry needs a unique LABEL=PATH")
        directory = Path(path).resolve()
        if not path or not directory.is_dir():
            parser.error(f"Evidence directory is missing for {label}")
        registered[label] = str(directory)
    os.environ["MRUBYC_STUDIO_EVIDENCE"] = json.dumps(registered)
    root = Path(__file__).resolve().parents[1]
    os.chdir(root)
    sys.path[:0] = [str(root / part) for part in
                    ("studio/src", "prototypes/stage1", "tests/stage2", ".")]
    if not os.environ.get("MRUBYC_PROFILER_MRBC"):
        os.environ.setdefault("MRUBYC_BYTECODE", "bundled")
    import uvicorn
    from mrubyc_profiler_studio.web.app import app
    if not 0 <= args.port <= 65535:
        parser.error("Port must be 0 through 65535")
    with socket.socket() as sock:
        host = "127.0.0.1"
        try:
            sock.bind((host, args.port))
        except OSError as exc:
            print(f"Port {args.port} unavailable ({exc}), choosing another.", flush=True)
            sock.bind((host, 0))
        sock.listen()
        port = sock.getsockname()[1]
        url = f"http://{host}:{port}/"
        print("Profiler Studio", url, flush=True)
        if args.browser:
            threading.Thread(target=webbrowser.open, args=(url,), daemon=True).start()
        server = uvicorn.Server(uvicorn.Config(app, host=host, port=port))
        try:
            server.run(sockets=[sock])
        except KeyboardInterrupt:
            # Uvicorn can re-raise Ctrl+C after completing its shutdown hooks.
            return


if __name__ == "__main__":
    main()
