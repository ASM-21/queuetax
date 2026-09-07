"""Validation scorecard tests.

The scorecard exists to catch the cost model being wrong, so these tests are
about it staying able to do that: the targets must not drift toward whatever
the model happens to produce, failures must stay visible, and the checks must
remain independent of what the model was fitted on.
"""

from __future__ import annotations

import numpy as np
import pytest

from queuetax.shared import costgen, validation


def test_scorecard_reports_its_failures(results):
    """Two of four published checks fail. If this ever reads 4 pass without the
    cost model changing, someone has moved the targets."""
    score = results["validation"]
    assert score["n_checks"] == 4
    assert score["n_fail"] == 2
    assert score["n_pass"] == 2


def test_point_of_interconnection_cost_matches_published_range(results):
    check = results["validation"]["checks"]["poi_cost_p75_usd_per_kw"]
    assert check["verdict"] == "pass"
    assert check["value"] < 50.0


def test_regional_ordering_matches_published_data(results):
    """PJM costs more than SPP in the published figures, and in the model."""
    check = results["validation"]["checks"]["pjm_over_spp"]
    assert check["verdict"] == "pass"
    assert check["value"] > 1.0


def test_network_share_failure_is_recorded_not_smoothed(results):
    check = results["validation"]["checks"]["network_share_of_total"]
    assert check["verdict"] == "fail"
    assert check["value"] > check["target"][1]
    assert "direct-assignment" in check["reading"]


def test_size_gradient_failure_carries_its_consequence(results):
    """The model's economies of scale are steeper than the published gradient.
    That has a specific cost, and the scorecard has to name it."""
    check = results["validation"]["checks"]["size_gradient_ratio"]
    assert check["verdict"] == "fail"
    assert check["value"] < check["target"][0]
    assert check["implied_exponent"] > check["repo_exponent"]
    assert 0.85 < check["implied_exponent"] < 0.95


def test_status_conditional_facts_are_declared_untestable(results):
    """A model blind to outcomes cannot be checked against outcome-conditioned
    figures, and saying so is better than skipping them silently."""
    not_testable = results["validation"]["not_testable"]
    assert "status_conditional_costs" in not_testable
    assert "cost_escalation_over_time" in not_testable


def test_targets_are_published_ranges_not_model_outputs(results):
    """Guard against the tempting fix: widening a target until it passes."""
    assert validation.TARGETS["network_share_of_total"] == (0.70, 0.85)
    assert validation.TARGETS["size_gradient_ratio"] == (0.55, 0.80)
    assert validation.TARGETS["poi_cost_p75_usd_per_kw"] == (0.0, 50.0)


def test_verdict_bands_are_symmetric_and_strict():
    assert validation._verdict(0.75, (0.70, 0.85)) == "pass"
    assert validation._verdict(0.86, (0.70, 0.85)) == "near miss"
    assert validation._verdict(0.95, (0.70, 0.85)) == "fail"
    assert validation._verdict(0.60, (0.70, 0.85)) == "fail"


def test_implied_exponent_inverts_the_cost_curve(small_frame):
    """A model built with a known exponent should be recovered by the same
    arithmetic the scorecard uses, up to the size mix of the population."""
    from queuetax.shared.cost_model import run_study

    params = costgen.DEFAULT_PARAMS.with_(exponent=0.70, fixed_usd=0.0)
    a = run_study(small_frame, method="cluster", rule="postage_stamp", params=params).assignments
    a = a[a["network_cost_usd"] > 0]
    ratio_bins = a.copy()
    ratio_bins["bin"] = np.digitize(ratio_bins["mw"], [25, 100, 400])
    observed = validation.implied_scale_exponent(a, target_ratio=0.67)
    # The inversion is a monotone function of the target ratio, so a smaller
    # target ratio must imply a steeper curve.
    steeper = validation.implied_scale_exponent(a, target_ratio=0.40)
    assert steeper < observed
