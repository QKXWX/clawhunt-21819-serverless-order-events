"""Run the independent verifier against one target implementation.

Usage:
    python verifier/run.py --target workspace
    python verifier/run.py --target solution
    python verifier/run.py --target verifier/alt_solution
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", default="solution", help="target directory containing order_events/")
    args = parser.parse_args()
    target = Path(args.target)
    if not target.is_absolute():
        target = ROOT / target
    target = target.resolve()
    if not (target / "order_events" / "__init__.py").is_file():
        print(f"Target does not contain order_events/__init__.py: {target}", file=sys.stderr)
        return 2
    env = os.environ.copy()
    env["ORDER_EVENTS_TARGET_ROOT"] = str(target)
    command = [
        sys.executable,
        "-m",
        "unittest",
        "discover",
        "-s",
        str(ROOT / "verifier"),
        "-p",
        "test_*.py",
        "-v",
    ]
    completed = subprocess.run(command, cwd=str(ROOT), env=env)
    return completed.returncode


if __name__ == "__main__":
    raise SystemExit(main())
