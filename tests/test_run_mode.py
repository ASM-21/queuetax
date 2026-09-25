"""Tests for the run-mode guard and the single source of calibration targets.

Both cover defects found in the close-out audit rather than during development,
which is why they are here: the CI configuration verified exact figures against
a reduced-draw pipeline run, and two files held their own copy of the same
calibration target.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("check_claims", ROOT / "tools" / "check_claims.py")
check_claims = importlib.util.module_from_spec(SPEC)
sys.modules["check_claims"] = check_claims
SPEC.loader.exec_module(check_claims)


def test_quick_runs_are_refused_by_the_claims_guard(tmp_path, monkeypatch):
    """A reduced-draw run moves Monte Carlo figures by more than the guard's
    tolerances. Saying so beats reporting nine drifted numbers."""
    monkeypatch.setattr(check_claims, "RESULTS", tmp_path)
    (tmp_path / "run_mode.json").write_text(
        json.dumps({"quick": True, "cascade_draws": 40, "tracks": ["2"], "complete": True})
    )
    problem = check_claims._reject_quick_results()
    assert problem is not None
    assert "--quick" in problem
    assert "run_all" in problem


def test_full_runs_are_accepted(tmp_path, monkeypatch):
    monkeypatch.setattr(check_claims, "RESULTS", tmp_path)
    (tmp_path / "run_mode.json").write_text(
        json.dumps({"quick": False, "cascade_draws": 200, "tracks": ["2"], "complete": True})
    )
    assert check_claims._reject_quick_results() is None


def test_partial_runs_warn_but_do_not_fail(tmp_path, monkeypatch, capsys):
    """Running one track is the normal way to iterate; it should not block the
    guard, only flag that other files may be older."""
    monkeypatch.setattr(check_claims, "RESULTS", tmp_path)
    (tmp_path / "run_mode.json").write_text(
        json.dumps({"quick": False, "cascade_draws": 200, "tracks": ["9"], "complete": False})
    )
    assert check_claims._reject_quick_results() is None
    assert "partial run" in capsys.readouterr().out


def test_missing_run_mode_is_not_an_error(tmp_path, monkeypatch):
    """Older results directories predate the marker and should still verify."""
    monkeypatch.setattr(check_claims, "RESULTS", tmp_path)
    assert check_claims._reject_quick_results() is None


def test_the_pipeline_records_the_mode_it_ran_in(results):
    """The marker must exist and be well formed whatever mode produced it."""
    mode = json.loads((ROOT / "results" / "run_mode.json").read_text())
    assert isinstance(mode["quick"], bool)
    assert isinstance(mode["cascade_draws"], int)
    assert mode["cascade_draws"] > 0
    assert isinstance(mode["tracks"], list)


def test_published_results_come_from_a_full_run(results, full_run_only):
    """What the committed results/ directory must be, as opposed to whatever
    a contributor happens to have on disk."""
    mode = json.loads((ROOT / "results" / "run_mode.json").read_text())
    assert mode["quick"] is False
    assert mode["cascade_draws"] >= 200


def test_calibration_targets_have_one_definition():
    """Two copies of a calibration target is two calibrations waiting to
    disagree."""
    from queuetax.shared import calibration

    tool = (ROOT / "tools" / "calibrate_costs.py").read_text()
    assert "calibration.TARGET_MEDIAN_USD_PER_KW" in tool
    assert "calibration.TARGET_MEAN_USD_PER_KW" in tool
    # The literals must live in exactly one module.
    assert tool.count("= 110.0") == 0
    assert tool.count("= 430.0") == 0
    assert calibration.TARGET_MEDIAN_USD_PER_KW == 110.0
    assert calibration.TARGET_MEAN_USD_PER_KW == 430.0


def test_ci_verifies_claims_against_a_full_run():
    """The audit's actual finding: the documented CI path ran the fast
    pipeline and then checked exact figures against it."""
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text()
    claims_job = ci.split("claims:", 1)[1]
    # Comments in that job explain why it cannot reuse the fast job's results,
    # so the assertion is about the steps that actually run.
    commands = [
        line for line in claims_job.splitlines()
        if "run:" in line or line.strip().startswith("python")
    ]
    assert any("check_claims" in line for line in commands)
    assert not any("--quick" in line for line in commands)
    # Tests that skip under reduced draws must still run somewhere, and this
    # is the only job with full-precision results.
    assert any("pytest" in line for line in commands)
    # Ordering matters: the guard reads counts and the exponent table, and the
    # tests exercise the guard, so both must be refreshed before pytest.
    order = [i for i, line in enumerate(commands)
             if any(k in line for k in ("collect_meta", "exponent_robustness", "pytest"))]
    labels = [next(k for k in ("collect_meta", "exponent_robustness", "pytest") if k in commands[i])
              for i in order]
    assert labels.index("pytest") > labels.index("collect_meta")
    assert labels.index("pytest") > labels.index("exponent_robustness")


def test_an_unfinished_run_is_refused(tmp_path, monkeypatch):
    """A run killed partway through leaves a mix of new and old results. The
    marker used to be written only at the start, so such a run claimed to be
    complete; this happened, and the guard accepted it."""
    monkeypatch.setattr(check_claims, "RESULTS", tmp_path)
    (tmp_path / "run_mode.json").write_text(json.dumps(
        {"quick": False, "cascade_draws": 200, "tracks": ["0"], "complete": True,
         "status": "running"}))
    problem = check_claims._reject_quick_results()
    assert problem is not None and "did not finish" in problem


def test_the_marker_is_rewritten_at_the_end_of_a_run():
    src = (ROOT / "queuetax" / "run_all.py").read_text()
    assert src.count('_write("run_mode.json", mode)') == 2
    assert 'mode["status"] = "finished"' in src


def test_published_results_come_from_a_finished_run(results, full_run_only):
    mode = json.loads((ROOT / "results" / "run_mode.json").read_text())
    assert mode.get("status") == "finished"
