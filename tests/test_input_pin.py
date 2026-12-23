"""The input pin: one workbook, verified on the way in and recorded on the way out.

Until October 2026, tools/fetch_data.py downloaded whatever the GitHub mirror's
main branch held, so the documented results could change without anyone
changing this repository, and the frame cache ignored which workbook it had
been built from. These tests pin both fixes.
"""

from __future__ import annotations

import ast
import hashlib
import importlib.util
import io
import json
import re
import sys
import tarfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PIN = json.loads((ROOT / "data" / "queue_source.json").read_text())


def _tool(name: str):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


fetch_data = _tool("fetch_data")
check_claims = _tool("check_claims")


def _fake_pin(tmp_path: Path, monkeypatch, content: bytes) -> dict:
    """Point fetch_data at a temporary repo whose pin expects `content`."""
    pin = json.loads(json.dumps(PIN))
    pin["sha256"] = hashlib.sha256(content).hexdigest()
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "queue_source.json").write_text(json.dumps(pin))
    monkeypatch.setattr(fetch_data, "ROOT", tmp_path)
    monkeypatch.setattr(fetch_data, "PIN", tmp_path / "data" / "queue_source.json")
    return pin


def test_the_pin_is_well_formed():
    assert re.fullmatch(r"[0-9a-f]{64}", PIN["sha256"])
    assert re.fullmatch(r"[0-9a-f]{40}", PIN["mirror"]["commit"])
    assert re.fullmatch(r"[0-9a-f]{40}", PIN["mirror"]["git_blob"])
    assert PIN["bytes"] > 10_000_000
    assert PIN["mirror"]["path"].endswith(PIN["file"])
    assert "refs/heads" not in json.dumps(PIN), "a branch is not a pin"


def test_the_pin_has_one_definition():
    """Every reader takes the pin from data/queue_source.json; no copies."""
    from queuetax.shared import ingest

    assert ingest.pinned_source() == fetch_data.load_pin() == PIN
    assert ingest.DEFAULT_FILE == PIN["file"]
    for folder in ("queuetax", "tools", "tests"):
        for path in (ROOT / folder).rglob("*.py"):
            text = path.read_text()
            assert PIN["sha256"] not in text, f"{path} carries its own copy of the digest"
            assert PIN["mirror"]["commit"] not in text, f"{path} carries its own commit"
    assert "refs/heads/main" not in (ROOT / "tools" / "fetch_data.py").read_text()


def test_the_fetch_tool_needs_only_the_standard_library():
    """It runs before `pip install`, so a third-party import would break setup."""
    tree = ast.parse((ROOT / "tools" / "fetch_data.py").read_text())
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module.split(".")[0])
    assert names - {"__future__"} <= set(sys.stdlib_module_names)


def test_a_matching_download_is_installed(tmp_path, monkeypatch):
    _fake_pin(tmp_path, monkeypatch, b"the pinned workbook")
    monkeypatch.setattr(fetch_data, "download", lambda pin: (b"the pinned workbook", "test"))
    assert fetch_data.main([]) == 0
    assert (tmp_path / "data" / PIN["file"]).read_bytes() == b"the pinned workbook"


def test_a_mismatched_download_is_refused(tmp_path, monkeypatch):
    _fake_pin(tmp_path, monkeypatch, b"the pinned workbook")
    monkeypatch.setattr(fetch_data, "download", lambda pin: (b"something else", "test"))
    assert fetch_data.main([]) == 1
    assert not (tmp_path / "data" / PIN["file"]).exists()
    assert not list((tmp_path / "data").glob("*.part"))


def test_a_mismatch_installs_only_when_explicitly_allowed(tmp_path, monkeypatch):
    _fake_pin(tmp_path, monkeypatch, b"the pinned workbook")
    monkeypatch.setattr(fetch_data, "download", lambda pin: (b"something else", "test"))
    assert fetch_data.main(["--allow-unverified"]) == 0
    assert (tmp_path / "data" / PIN["file"]).read_bytes() == b"something else"


def test_an_existing_file_is_verified_not_trusted(tmp_path, monkeypatch):
    _fake_pin(tmp_path, monkeypatch, b"the pinned workbook")
    (tmp_path / "data" / PIN["file"]).write_bytes(b"tampered")

    def no_download(pin):
        raise AssertionError("an existing file must be checked, not replaced")

    monkeypatch.setattr(fetch_data, "download", no_download)
    assert fetch_data.main([]) == 1
    assert fetch_data.main(["--check"]) == 1


def test_a_local_copy_is_checked_like_a_download(tmp_path, monkeypatch):
    _fake_pin(tmp_path, monkeypatch, b"the pinned workbook")
    mine = tmp_path / "from_berkeley_lab.xlsx"
    mine.write_bytes(b"re-saved, different metadata")
    assert fetch_data.main(["--from-file", str(mine)]) == 1
    mine.write_bytes(b"the pinned workbook")
    assert fetch_data.main(["--from-file", str(mine)]) == 0


def test_the_tarball_member_is_the_pinned_path_not_a_lookalike():
    """The old matcher took the first member whose name ended in the file name."""
    path = PIN["mirror"]["path"]
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for name, body in ((f"repo-abc/backup/{path}", b"decoy"), (f"repo-abc/{path}", b"real")):
            info = tarfile.TarInfo(name)
            info.size = len(body)
            tar.addfile(info, io.BytesIO(body))
    assert fetch_data.extract_member(buf.getvalue(), path) == b"real"
    with pytest.raises(LookupError):
        fetch_data.extract_member(buf.getvalue(), "data/not_there.xlsx")


def test_the_tarball_url_names_the_commit():
    url = fetch_data.tarball_url(PIN)
    assert url.endswith(PIN["mirror"]["commit"])
    assert "refs/heads" not in url


def test_an_unreachable_tarball_host_falls_back_to_git(monkeypatch):
    def blocked(pin):
        raise OSError("HTTP Error 403: Forbidden")

    monkeypatch.setattr(fetch_data, "via_tarball", blocked)
    monkeypatch.setattr(fetch_data, "via_git", lambda pin: b"from git")
    data, source = fetch_data.download(PIN)
    assert data == b"from git"
    assert PIN["mirror"]["commit"] in source


def test_the_frame_cache_is_keyed_on_the_input_workbook():
    """The defect: a different workbook returned the frame built from the old one."""
    from queuetax.shared import data
    from queuetax.shared.costgen import DEFAULT_PARAMS

    assert data._cache_key(DEFAULT_PARAMS, 12, "a" * 64) != data._cache_key(
        DEFAULT_PARAMS, 12, "b" * 64
    )


def test_the_frame_cache_is_keyed_on_the_code_that_builds_it(monkeypatch):
    from queuetax.shared import data
    from queuetax.shared.costgen import DEFAULT_PARAMS

    monkeypatch.setattr(data, "_code_digest", lambda: "before")
    before = data._cache_key(DEFAULT_PARAMS, 12, "a" * 64)
    monkeypatch.setattr(data, "_code_digest", lambda: "after")
    assert data._cache_key(DEFAULT_PARAMS, 12, "a" * 64) != before
    assert {"ingest.py", "costgen.py", "schema.py"} <= set(data.FRAME_MODULES)


def test_the_frame_cache_is_keyed_on_the_pandas_version(monkeypatch):
    """The defect: the cache is a pickle, and a frame pickled under pandas 3
    cannot be read by pandas 2 (it crashed the test suite), while one pickled
    under pandas 2 hands pandas 3 a frame built with pandas 2's semantics."""
    from queuetax.shared import data
    from queuetax.shared.costgen import DEFAULT_PARAMS

    monkeypatch.setattr(data.pd, "__version__", "2.3.3")
    before = data._cache_key(DEFAULT_PARAMS, 12, "a" * 64)
    monkeypatch.setattr(data.pd, "__version__", "3.1.2")
    assert data._cache_key(DEFAULT_PARAMS, 12, "a" * 64) != before


def test_the_local_workbook_is_the_pinned_one():
    from queuetax.shared import ingest

    if not ingest.data_path().exists():
        pytest.skip("workbook not fetched; run tools/fetch_data.py")
    fingerprint = ingest.input_fingerprint()
    assert fingerprint["matches_pinned"], (
        "data/ holds a workbook other than the pinned one; documented figures "
        "will not reproduce. Run tools/fetch_data.py --check."
    )
    assert fingerprint["bytes"] == PIN["bytes"]


def test_the_guard_refuses_results_from_another_workbook(tmp_path, monkeypatch):
    monkeypatch.setattr(check_claims, "RESULTS", tmp_path)
    (tmp_path / "run_mode.json").write_text(json.dumps({
        "quick": False, "cascade_draws": 200, "tracks": ["0"], "complete": True,
        "status": "finished", "input": {"sha256": "0" * 64},
    }))
    problem = check_claims._reject_quick_results()
    assert problem is not None and "not the pinned file" in problem
    assert "fetch_data" in problem


def test_the_guard_accepts_results_from_the_pinned_workbook(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(check_claims, "RESULTS", tmp_path)
    (tmp_path / "run_mode.json").write_text(json.dumps({
        "quick": False, "cascade_draws": 200, "tracks": ["0"], "complete": True,
        "status": "finished", "input": {"sha256": PIN["sha256"]},
    }))
    assert check_claims._reject_quick_results() is None
    assert "[warn]" not in capsys.readouterr().out


def test_the_guard_warns_when_results_do_not_say_which_workbook(tmp_path, monkeypatch, capsys):
    """Results older than the pin still verify, but not silently."""
    monkeypatch.setattr(check_claims, "RESULTS", tmp_path)
    (tmp_path / "run_mode.json").write_text(json.dumps({
        "quick": False, "cascade_draws": 200, "tracks": ["0"], "complete": True,
        "status": "finished",
    }))
    assert check_claims._reject_quick_results() is None
    assert "does not record which queue workbook" in capsys.readouterr().out


def test_published_results_record_the_pinned_workbook(results, full_run_only):
    for name in ("run_mode", "track0_data"):
        used = results[name]["input"]
        assert used["sha256"] == PIN["sha256"], f"{name} came from another workbook"
        assert used["matches_pinned"] is True


def test_the_release_metadata_agrees_with_itself():
    """CITATION.cff and pyproject.toml each state the version; one number,
    two places, kept equal by a test rather than by memory."""
    import tomllib

    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    citation = (ROOT / "CITATION.cff").read_text()
    version = re.search(r"^version:\s*(\S+)", citation, re.M).group(1)
    assert version == project["version"]
    assert re.search(r'^date-released:\s*"\d{4}-\d{2}-\d{2}"', citation, re.M)
