"""Run all four validation checks and assert their expected outcomes."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PYTHON = sys.executable


def run(command: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, cwd=ROOT, text=True, capture_output=True)


def last_lines(text: str, count: int = 8) -> str:
    lines = [line for line in text.splitlines() if line.strip()]
    return "\n".join(lines[-count:])


def main() -> int:
    checks: list[tuple[str, list[str], str]] = [
        (
            "initial workspace basic tests pass",
            [PYTHON, "-m", "unittest", "discover", "-s", "workspace/tests", "-t", "workspace", "-v"],
            "zero",
        ),
        (
            "initial workspace fails advanced verifier (expected)",
            [PYTHON, "verifier/run.py", "--target", "workspace"],
            "nonzero",
        ),
        (
            "reference solution passes verifier",
            [PYTHON, "verifier/run.py", "--target", "solution"],
            "zero",
        ),
        (
            "alternative correct implementation passes verifier",
            [PYTHON, "verifier/run.py", "--target", "verifier/alt_solution"],
            "zero",
        ),
    ]

    all_ok = True
    for name, command, expected in checks:
        completed = run(command)
        ok = completed.returncode == 0 if expected == "zero" else completed.returncode != 0
        all_ok = all_ok and ok
        print(f"[{'PASS' if ok else 'FAIL'}] {name} (exit {completed.returncode})")
        if not ok:
            print(last_lines(completed.stdout + "\n" + completed.stderr))

    print("All verification expectations met." if all_ok else "Verification expectations were not met.")
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
