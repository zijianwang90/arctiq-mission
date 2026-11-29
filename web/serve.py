"""Serves the interactive presentation on this machine.

    uv run python web/serve.py --profile arctiq-free              # live mode, dev target
    uv run python web/serve.py --read-only                        # replay recorded evidence

Live mode runs the demo scripts with the local Databricks CLI profile, so
credentials stay on this machine and never reach the browser. The server
binds to 127.0.0.1 only.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import uvicorn

WEB = Path(__file__).resolve().parent
sys.path.insert(0, str(WEB))

from presentation.actions import ActionRunner  # noqa: E402
from presentation.app import create_app  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--target", default="dev")
    parser.add_argument("--profile", help="Databricks CLI profile for live actions")
    parser.add_argument("--read-only", action="store_true", help="disable live actions")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    runner = ActionRunner(target=args.target, profile=args.profile, python=sys.executable)
    app = create_app(evidence_dir=WEB.parent / "evidence" / args.target,
                     static_dir=WEB / "static", runner=runner, read_only=args.read_only,
                     target=args.target)
    mode = "read-only" if args.read_only else "live"
    print(f"Kestrel presentation ({mode}, target {args.target}): http://127.0.0.1:{args.port}")
    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
