"""Cost generator tests.

The two properties worth guarding are not accuracy (the dollars are modeled,
so they cannot be accurate) but neutrality: the generator must not know about
technology, and it must not know about outcomes. If either guarantee breaks,
tracks 4 and 5 are measuring an assumption.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from queuetax.shared import costgen
from queuetax.shared.costgen import DEFAULT_PARAMS


def test_draws_are_deterministic_across_calls():
    a = costgen.locus_headroom_mw("PJM | Berks, PA")
    b = costgen.locus_headroom_mw("PJM | Berks, PA")
    assert a == b
    assert costgen.locus_headroom_mw("PJM | York, PA") != a


def test_draws_depend_on_the_key_not_on_call_order():
    first = [costgen.locus_cost_factor(k) for k in ("a", "b", "c")]
    second = [costgen.locus_cost_factor(k) for k in ("c", "b", "a")][::-1]
    assert first == second


def test_upgrade_cost_has_economies_of_scale():
    one = costgen.upgrade_cost_usd(100.0, "L")
    two = costgen.upgrade_cost_usd(200.0, "L")
    assert one < two < 2 * one


def test_upgrade_cost_is_zero_for_no_shortfall():
    assert costgen.upgrade_cost_usd(0.0, "L") == 0.0
    assert costgen.upgrade_cost_usd(-5.0, "L") == 0.0


def test_linear_exponent_removes_the_scale_advantage():
    p = DEFAULT_PARAMS.with_(exponent=1.0, fixed_usd=0.0)
    one = costgen.upgrade_cost_usd(100.0, "L", p)
    two = costgen.upgrade_cost_usd(200.0, "L", p)
    assert two == pytest.approx(2 * one, rel=1e-9)


def test_cost_model_has_no_technology_term(small_frame):
    """Permuting the technology column must not move a single dollar."""
    from queuetax.shared.cost_model import run_study

    base = run_study(small_frame, method="cluster", rule="postage_stamp")
    shuffled = small_frame.copy()
    rng = np.random.default_rng(0)
    shuffled["technology"] = rng.permutation(shuffled["technology"].to_numpy())
    other = run_study(shuffled, method="cluster", rule="postage_stamp")
    merged = base.assignments.merge(
        other.assignments, on="project_id", suffixes=("_a", "_b")
    )
    assert np.allclose(merged["network_cost_usd_a"], merged["network_cost_usd_b"])


def test_cost_model_has_no_outcome_term(small_frame):
    """Permuting outcomes must not move a single dollar either."""
    from queuetax.shared.cost_model import run_study

    base = run_study(small_frame, method="cluster", rule="postage_stamp")
    shuffled = small_frame.copy()
    rng = np.random.default_rng(1)
    shuffled["outcome"] = rng.permutation(shuffled["outcome"].to_numpy())
    other = run_study(shuffled, method="cluster", rule="postage_stamp")
    merged = base.assignments.merge(
        other.assignments, on="project_id", suffixes=("_a", "_b")
    )
    assert np.allclose(merged["network_cost_usd_a"], merged["network_cost_usd_b"])


def test_attach_cost_inputs_is_stable_under_row_order(small_frame):
    a = costgen.attach_cost_inputs(small_frame)
    b = costgen.attach_cost_inputs(small_frame.iloc[::-1]).sort_index()
    assert np.allclose(a["poi_cost_usd"], b["poi_cost_usd"])
    assert np.allclose(a["locus_headroom_mw"], b["locus_headroom_mw"])


def test_calibration_reproduces_the_published_pjm_statistics(full_frame):
    """The fitted parameters must still hit the LBNL anchors they were fit to.

    Targets are the pooled median and mean assigned cost per kW for PJM
    requests entering 2020 or later, built from LBNL's published per-status
    figures. A change to the cost curve that silently moves the level fails
    here.
    """
    from queuetax.shared.cost_model import run_study

    res = run_study(
        full_frame[full_frame["region"] == "PJM"], method="cluster", rule="postage_stamp"
    )
    recent = res.assignments[res.assignments["q_year"] >= 2020]
    stats = costgen.summarize_per_kw(recent["total_cost_usd"], recent["mw"])
    assert 90 <= stats["median_usd_per_kw"] <= 130
    assert 330 <= stats["mean_usd_per_kw"] <= 500


def test_published_anchors_are_recorded_verbatim():
    a = costgen.LBNL_PJM_ANCHORS
    assert a["complete_mean"] == 84.0
    assert a["withdrawn_mean"] == 599.0
    assert a["complete_mean_2000_2019"] == 42.0


def test_summarize_per_kw_ignores_degenerate_rows():
    out = costgen.summarize_per_kw(
        pd.Series([1000.0, np.nan, 2000.0]), pd.Series([1.0, 1.0, 0.0])
    )
    assert out["n"] == 1
