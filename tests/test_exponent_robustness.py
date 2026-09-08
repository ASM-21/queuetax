"""Exponent robustness tests.

The scaling exponent is the only modeling choice in the repo that changes a
headline rather than a decimal, so these tests guard both the mechanism that
isolates it (refitting the cost level at each exponent) and the conclusion it
supports (one claim depends on it, the rest do not).
"""

from __future__ import annotations

import pytest

from queuetax.shared import calibration, costgen


def test_refit_holds_the_cost_level_across_exponents(small_frame, full_frame):
    """Without refitting, changing the exponent moves the gradient AND the
    level, and any comparison between exponents confounds the two."""
    params, fit = calibration.fit_scale_for_exponent(full_frame, 0.90, tolerance=3.0)
    assert fit["converged"]
    assert params.exponent == 0.90
    assert params.scale_usd != costgen.DEFAULT_PARAMS.scale_usd
    assert abs(fit["achieved_median_usd_per_kw"] - fit["target_median_usd_per_kw"]) <= 3.0


def test_refit_at_the_default_exponent_recovers_the_default_scale(full_frame):
    params, fit = calibration.fit_scale_for_exponent(full_frame, 0.70, tolerance=3.0)
    assert fit["converged"]
    assert params.scale_usd == pytest.approx(costgen.DEFAULT_PARAMS.scale_usd, rel=0.10)


def test_both_exponents_are_reported(results):
    expo = results["exponent_robustness"]
    assert expo["exponents"] == [0.70, 0.90]
    for column in expo["columns"]:
        assert column["calibration"]["converged"]


def test_only_the_saving_claim_depends_on_the_exponent(results):
    """The point of the whole exercise: which headlines are exponent-proof."""
    stability = results["exponent_robustness"]["stability"]
    assert stability["track1_cluster_saving_share"]["relative_range"] > 0.5
    assert stability["track2_cascade_follows_upgrade"]["relative_range"] < 0.10
    assert stability["track6_regional_spread_ratio"]["relative_range"] < 0.10
    assert stability["track1_share_pays_more"]["relative_range"] < 0.30


def test_redistribution_stays_a_minority_at_both_exponents(results):
    for column in results["exponent_robustness"]["columns"]:
        assert column["track1_share_pays_more"] < 0.5
        assert column["track1_share_pays_less"] > column["track1_share_pays_more"]


def test_the_evidence_implied_exponent_passes_more_held_out_checks(results):
    """Refitting at 0.90 makes the published size gradient come out right,
    which is the self-consistency check on the implied-exponent arithmetic. It
    is not independent evidence that 0.90 is correct."""
    by_exp = {c["exponent"]: c for c in results["exponent_robustness"]["columns"]}
    assert by_exp[0.90]["validation_size_gradient_verdict"] == "pass"
    assert by_exp[0.70]["validation_size_gradient_verdict"] == "fail"
    assert by_exp[0.90]["validation_n_pass"] > by_exp[0.70]["validation_n_pass"]


def test_the_network_share_check_fails_at_both_exponents(results):
    """The other held-out failure is not an exponent problem, and adopting a
    different exponent must not be read as fixing it."""
    for column in results["exponent_robustness"]["columns"]:
        assert column["validation_network_share"] > 0.85


def test_refit_saving_differs_from_the_unrefit_sweep(results):
    """The two numbers answer different questions and must not be conflated."""
    refit = {c["exponent"]: c for c in results["exponent_robustness"]["columns"]}[0.90]
    sweep = [
        r for r in results["track8_falsification"]["attacks"]["d_no_scale_economies"]["table"]
        if r["exponent"] == 0.90
    ][0]
    assert refit["track1_cluster_saving_share"] != sweep["cluster_saving_share"]
    assert refit["track1_cluster_saving_share"] > sweep["cluster_saving_share"]
