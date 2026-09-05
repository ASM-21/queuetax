"""Download the LBNL "Queued Up" workbook into data/.

emp.lbl.gov is unreachable from some environments (including the one this repo
was built in), so the default source is the public GitHub mirror. If you can
reach Berkeley Lab directly, prefer the original and set QUEUETAX_DATA to your
copy instead of running this.

    python tools/fetch_data.py
"""

from __future__ import annotations

import io
import sys
import tarfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "data" / "LBNL_Ix_Queue_Data_File_thru2024_v2.xlsx"
TARBALL = (
    "https://codeload.github.com/keanuhea/interconnection-queue-analysis/"
    "tar.gz/refs/heads/main"
)
MEMBER_SUFFIX = "data/LBNL_Ix_Queue_Data_File_thru2024_v2.xlsx"


def main() -> int:
    if DEST.exists():
        print(f"already present: {DEST.relative_to(ROOT)}")
        return 0
    DEST.parent.mkdir(parents=True, exist_ok=True)
    print(f"downloading {TARBALL}")
    with urllib.request.urlopen(TARBALL, timeout=180) as response:
        payload = response.read()
    with tarfile.open(fileobj=io.BytesIO(payload), mode="r:gz") as tar:
        member = next((m for m in tar.getmembers() if m.name.endswith(MEMBER_SUFFIX)), None)
        if member is None:
            print("workbook not found in the mirror tarball", file=sys.stderr)
            return 1
        extracted = tar.extractfile(member)
        if extracted is None:
            print("could not read the workbook from the tarball", file=sys.stderr)
            return 1
        DEST.write_bytes(extracted.read())
    print(f"wrote {DEST.relative_to(ROOT)} ({DEST.stat().st_size / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
