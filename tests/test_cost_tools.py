"""Tests for the two tools that replace the modeled dollars.

Neither test touches the network: the fetcher's failure path is exercised by
patching the opener, which is also the path a sandboxed build actually takes.
"""

from __future__ import annotations

import importlib.util
import sys
import urllib.error
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


fetch_cost_data = _load("fetch_cost_data")
fit_observed_costs = _load("fit_observed_costs")


def test_every_region_has_a_published_file_and_a_source_page():
    """The file names were read off each brief's publication page, so a reader
    can check them against the source rather than trusting them."""
    assert set(fetch_cost_data.REGIONS) == {"pjm", "miso", "spp", "nyiso"}
    assert set(fetch_cost_data.PUBLICATION_PAGES) == set(fetch_cost_data.REGIONS)
    for name in fetch_cost_data.REGIONS.values():
        assert name.endswith(".xlsx")
    assert fetch_cost_data.BASE.startswith("https://eta-publications.lbl.gov/")


def test_a_blocked_host_fails_with_directions_not_a_traceback(tmp_path, monkeypatch, capsys):
    """This is the path a sandboxed build takes. It has to say that the block
    is the network's, and where to get the file by hand."""
    monkeypatch.setattr(fetch_cost_data, "DEST", tmp_path / "costs")
    monkeypatch.setattr(fetch_cost_data, "ROOT", tmp_path)

    def refuse(*args, **kwargs):
        raise urllib.error.URLError("Host not in allowlist")

    monkeypatch.setattr(fetch_cost_data.urllib.request, "urlopen", refuse)
    assert fetch_cost_data.fetch("pjm") is None
    err = capsys.readouterr().err
    assert "your network, not Berkeley Lab" in err
    assert fetch_cost_data.PUBLICATION_PAGES["pjm"] in err


def test_an_unknown_region_is_refused(capsys):
    assert fetch_cost_data.main(["atlantis"]) == 2


def test_an_existing_file_is_not_downloaded_again(tmp_path, monkeypatch):
    monkeypatch.setattr(fetch_cost_data, "DEST", tmp_path)
    monkeypatch.setattr(fetch_cost_data, "ROOT", tmp_path.parent)
    (tmp_path / fetch_cost_data.REGIONS["spp"]).write_bytes(b"x")

    def must_not_be_called(*args, **kwargs):
        raise AssertionError("re-downloaded a file that was already present")

    monkeypatch.setattr(fetch_cost_data.urllib.request, "urlopen", must_not_be_called)
    assert fetch_cost_data.fetch("spp") is not None


@pytest.fixture()
def workbook_with_a_decoy(full_frame, tmp_path):
    """Published workbooks carry documentation sheets beside the data."""
    rng = np.random.default_rng(5)
    sample = full_frame.sample(3000, random_state=9)
    cost = 2.8e5 * sample["mw"].to_numpy(float) ** 0.84 * np.exp(
        rng.normal(0, 0.85, len(sample))
    )
    path = tmp_path / "costs.xlsx"
    with pd.ExcelWriter(path) as writer:
        pd.DataFrame({"note": ["read me first"]}).to_excel(
            writer, sheet_name="Read Me", index=False
        )
        pd.DataFrame(
            {
                "entity": sample["entity"],
                "queue_id": sample["q_id"],
                "network_upgrade_cost": cost,
                "capacity_mw": sample["mw"],
            }
        ).to_excel(writer, sheet_name="Data", index=False)
    return path


def test_the_data_sheet_is_found_past_the_documentation(workbook_with_a_decoy, capsys):
    costs = fit_observed_costs.read_any(workbook_with_a_decoy)
    assert "'Data'" in capsys.readouterr().out
    assert "network_cost_usd" in costs.columns
    assert len(costs) == 3000


def test_the_fitter_writes_parameters_the_pipeline_can_read(
    workbook_with_a_decoy, tmp_path, monkeypatch
):
    out = tmp_path / "params.json"
    monkeypatch.setattr(fit_observed_costs, "DEFAULT_OUT", out)
    monkeypatch.setattr(fit_observed_costs, "ROOT", tmp_path)
    assert fit_observed_costs.main([str(workbook_with_a_decoy)]) == 0
    assert out.exists()

    from queuetax.shared import observed_costs

    monkeypatch.setenv("QUEUETAX_COST_PARAMS", str(out))
    params = observed_costs.params_from_env()
    assert params.exponent == pytest.approx(0.84, abs=0.03)


def test_thin_coverage_is_warned_about(workbook_with_a_decoy, tmp_path, monkeypatch, capsys):
    """Three thousand rows is under a tenth of the queue. The fit still runs;
    the warning is what stops that being invisible."""
    monkeypatch.setattr(fit_observed_costs, "DEFAULT_OUT", tmp_path / "p.json")
    monkeypatch.setattr(fit_observed_costs, "ROOT", tmp_path)
    fit_observed_costs.main([str(workbook_with_a_decoy)])
    assert "under a tenth of the queue" in capsys.readouterr().out


def test_a_missing_input_points_at_the_fetcher(tmp_path, capsys):
    assert fit_observed_costs.main([str(tmp_path / "nope.xlsx")]) == 1
    assert "fetch_cost_data" in capsys.readouterr().err


def test_the_docs_no_longer_overstate_why_the_dollars_are_modeled():
    """An earlier version said the data had no mirror and that the host
    returned 403, implying Berkeley Lab refused. Neither was established: the
    block was this sandbox's egress allowlist."""
    readme = (ROOT / "README.md").read_text()
    assert "no mirror exists" not in readme
    assert "allowlist" in readme
    assert "fetch_cost_data.py" in readme


def test_fetched_cost_data_can_never_be_committed(tmp_path):
    """NOTICE says Berkeley Lab's data is not redistributed. That has to be
    enforced by the ignore rules, not by remembering, because `git add -A`
    after a fetch is the ordinary thing to do."""
    import subprocess

    # Ignore rules only mean anything inside a git working tree. A release
    # tarball or a `git archive` export has no .git, and nothing there can be
    # committed, so there is nothing to check. CI checks out a real repository,
    # which is where this assertion has teeth.
    inside = subprocess.run(
        ["git", "rev-parse", "--is-inside-work-tree"],
        cwd=ROOT, capture_output=True, text=True,
    )
    if inside.returncode != 0:
        pytest.skip("not a git working tree; ignore rules do not apply")

    probe = ["data/costs/" + name for name in fetch_cost_data.REGIONS.values()]
    probe += ["data/costs/params.json", "data/LBNL_Ix_Queue_Data_File_thru2024_v2.xlsx"]
    # The partial file fetch_data.py writes before an atomic rename.
    probe += ["data/LBNL_Ix_Queue_Data_File_thru2024_v2.xlsx.part"]
    result = subprocess.run(
        ["git", "check-ignore", "--no-index", *probe],
        cwd=ROOT, capture_output=True, text=True,
    )
    ignored = set(result.stdout.split())
    assert ignored == set(probe), f"would be committed: {set(probe) - ignored}"
