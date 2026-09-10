"""Record repo-level counts so the README cannot quote a stale one.

Test counts and figure counts are exactly the kind of number that rots in
prose: someone adds a test, nothing fails, and the README says 89 forever.
This writes them to results/meta.json and check_claims verifies the README
against it.

    python tools/collect_meta.py
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def count_tests() -> int:
    out = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q"],
        cwd=ROOT, capture_output=True, text=True, check=False,
    )
    for line in reversed(out.stdout.splitlines()):
        if "test" in line and "collected" in line:
            return int(line.split()[0])
    # pytest -q prints "N tests collected" only in some versions; fall back to
    # counting the collected node ids.
    return sum(1 for line in out.stdout.splitlines() if "::" in line)


def main() -> int:
    payload = {
        "n_tests": count_tests(),
        "n_figures": len(list((ROOT / "figures").glob("*.png"))),
        "n_tracks": len(list((ROOT / "queuetax" / "tracks").glob("track*.py"))),
        "n_result_files": len(list((ROOT / "results").glob("*.json"))),
    }
    (ROOT / "results").mkdir(exist_ok=True)
    (ROOT / "results" / "meta.json").write_text(json.dumps(payload, indent=2))
    try:
        print(json.dumps(payload, indent=2))
    except BrokenPipeError:
        # Piping into head is a normal way to run this; do not fail because
        # the reader stopped listening.
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
