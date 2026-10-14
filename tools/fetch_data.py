"""Download the Berkeley Lab queue workbook every documented figure was computed from.

The file is Lawrence Berkeley National Laboratory's "Queued Up" data file
(2025 edition, requests through 2024, v2), which Berkeley Lab publishes at
https://emp.lbl.gov/queues. This script takes it from a public GitHub mirror
pinned to one commit, and installs it only if its SHA-256 matches the digest
in data/queue_source.json. Without the pin, the download was whatever the
mirror's owner had last committed, so the documented results could have
drifted without anyone changing this repository.

    python tools/fetch_data.py                    # download and verify
    python tools/fetch_data.py --check            # verify what is in data/
    python tools/fetch_data.py --from-file PATH   # verify and install your own
                                                  # copy, e.g. Berkeley Lab's

If the tarball host is unreachable, the pinned commit is fetched with git
instead. A file that does not match is refused. --allow-unverified installs it
anyway; the pipeline records its digest and tools/check_claims.py then refuses
to verify the documented figures against it, because they are not the same
study.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PIN = ROOT / "data" / "queue_source.json"


def load_pin(path: Path | None = None) -> dict:
    return json.loads((path or PIN).read_text())


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def tarball_url(pin: dict) -> str:
    repo = pin["mirror"]["repository"].removeprefix("https://github.com/")
    return f"https://codeload.github.com/{repo}/tar.gz/{pin['mirror']['commit']}"


def extract_member(payload: bytes, member_path: str) -> bytes:
    """One file out of a GitHub tarball, whose top folder is <repo>-<commit>/."""
    with tarfile.open(fileobj=io.BytesIO(payload), mode="r:gz") as tar:
        for member in tar.getmembers():
            if member.isfile() and member.name.split("/", 1)[-1] == member_path:
                handle = tar.extractfile(member)
                if handle is not None:
                    return handle.read()
    raise LookupError(f"{member_path} is not in the tarball")


def via_tarball(pin: dict, timeout: float = 180.0) -> bytes:
    with urllib.request.urlopen(tarball_url(pin), timeout=timeout) as response:
        payload = response.read()
    return extract_member(payload, pin["mirror"]["path"])


def via_git(pin: dict) -> bytes:
    """Fetch only the pinned commit and read the one file out of it."""
    git = shutil.which("git")
    if git is None:
        raise RuntimeError("git is not installed")
    with tempfile.TemporaryDirectory() as tmp:
        def run(*args: str) -> bytes:
            return subprocess.run(
                [git, "-C", tmp, *args], check=True, capture_output=True
            ).stdout

        run("init", "-q")
        run("fetch", "-q", "--depth", "1", pin["mirror"]["repository"], pin["mirror"]["commit"])
        return run("show", f"FETCH_HEAD:{pin['mirror']['path']}")


def download(pin: dict) -> tuple[bytes, str]:
    try:
        return via_tarball(pin), tarball_url(pin)
    except (OSError, LookupError, tarfile.TarError) as exc:
        print(f"tarball download failed ({exc}); fetching the pinned commit with git")
    return via_git(pin), f"git fetch {pin['mirror']['repository']} {pin['mirror']['commit']}"


def _mismatch(got: str, pin: dict, what: str) -> str:
    return (
        f"{what} has SHA-256 {got[:16]}..., not the pinned {pin['sha256'][:16]}... "
        f"({pin['dataset']}). Documented results were computed from the pinned "
        "file. A copy downloaded from Berkeley Lab can differ byte for byte even "
        "when its records match, because re-saved workbooks carry different "
        "metadata."
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true", help="verify the file already in data/")
    ap.add_argument("--from-file", type=Path, help="install and verify a local copy")
    ap.add_argument(
        "--allow-unverified", action="store_true",
        help="install a file whose digest does not match (documented figures will not verify)",
    )
    args = ap.parse_args(argv)
    pin = load_pin()
    dest = ROOT / "data" / pin["file"]

    if args.from_file is None and (args.check or dest.exists()):
        if not dest.exists():
            print(f"missing: {dest.relative_to(ROOT)}. Run without --check to download it.")
            return 1
        got = sha256_file(dest)
        if got == pin["sha256"]:
            print(f"verified: {dest.relative_to(ROOT)} matches the pinned SHA-256")
            return 0
        print(_mismatch(got, pin, str(dest.relative_to(ROOT))), file=sys.stderr)
        if args.allow_unverified:
            print("kept anyway (--allow-unverified)")
            return 0
        print("Delete it and rerun to download the pinned file, or rerun with "
              "--allow-unverified to keep it.", file=sys.stderr)
        return 1

    if args.from_file is not None:
        data, source = args.from_file.read_bytes(), str(args.from_file)
    else:
        print(f"downloading {pin['file']} from {pin['mirror']['repository']} "
              f"at commit {pin['mirror']['commit'][:12]}")
        try:
            data, source = download(pin)
        except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
            print(f"download failed: {exc}", file=sys.stderr)
            return 1

    got = sha256_bytes(data)
    if got != pin["sha256"]:
        print(_mismatch(got, pin, source), file=sys.stderr)
        if not args.allow_unverified:
            print("Not installed. Rerun with --allow-unverified to install it anyway.",
                  file=sys.stderr)
            return 1
        print("installing anyway (--allow-unverified)")

    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    part.write_bytes(data)
    part.replace(dest)
    status = "matches the pinned SHA-256" if got == pin["sha256"] else "DOES NOT match the pin"
    print(f"wrote {dest.relative_to(ROOT)} ({len(data) / 1e6:.1f} MB), {status}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
