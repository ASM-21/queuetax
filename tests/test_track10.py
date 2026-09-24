"""Track 10 tests.

This track represents a specific regulation, so the tests are about the
representation being faithful: the right tiers, the materiality condition
applied as written, and the conclusions traceable to the rule rather than to a
modeling choice.
"""

from __future__ import annotations

import numpy as np
import pytest

from queuetax.tracks import track10_penalty as t10


def test_tiers_are_the_ones_the_rule_sets():
    """5% in cluster restudy, 10% in the facilities study, 20% after an
    executed agreement, as a share of assigned network upgrade cost."""
    assert t10.PENALTY_TIERS == {"restudy": 0.05, "facilities": 0.10, "post_agreement": 0.20}


def test_phase_boundaries_follow_queue_tenure():
    cfg = t10.PenaltyConfig()
    tenure = np.array([100.0, 600.0, 750.0, 900.0])
    phases = t10.phase_of(tenure, cfg, agreement_day=792.0)
    assert list(phases) == ["cluster_study", "restudy", "facilities", "post_agreement"]
    rates = t10.penalty_rate(phases)
    assert list(rates) == [0.0, 0.05, 0.10, 0.20]


def test_cluster_study_withdrawals_owe_no_upgrade_penalty():
    """The earliest tier is set on study costs, not upgrade costs, and those
    withdrawals shift no upgrade cost in this model."""
    rates = t10.penalty_rate(np.array(["cluster_study"]))
    assert rates[0] == 0.0


def test_penalty_rates_can_be_overridden_for_counterfactuals():
    custom = {"restudy": 0.30, "facilities": 0.30, "post_agreement": 0.30}
    rates = t10.penalty_rate(np.array(["restudy", "post_agreement"]), custom)
    assert list(rates) == [0.30, 0.30]


def test_penalties_cover_under_half_of_the_shift(results):
    """F12 as rescoped. The earlier 77.5% rested on an unchecked assumption
    about who had signed; the grounded figure is under half."""
    head = results["track10_penalty"]["headline"]
    assert 0.35 < head["coverage_ratio"] < 0.55
    assert head["shortfall_usd"] > 0
    assert head["cost_shifted_usd"] > 0


def test_the_coverage_bounds_are_ordered(results):
    """Every assumption about phase lands between the two extreme tiers, and
    the grounded estimate sits near the bottom of that range."""
    sens = results["track10_penalty"]["sensitivities"]
    head = results["track10_penalty"]["headline"]["coverage_ratio"]
    assert (sens["all_at_lowest_tier"]["coverage_ratio"]
            < head
            < sens["best_reporting_region_signed_share"]["coverage_ratio"]
            < sens["every_long_tenure_withdrawal_signed"]["coverage_ratio"]
            < sens["all_at_top_tier"]["coverage_ratio"])


def test_the_signed_share_is_measured_not_assumed(results):
    """The assumption that drove F12 and F13 wrong: tenure past the agreement
    milestone treated as evidence of a signed agreement."""
    m = results["track10_penalty"]["signed_share_measurement"]
    assert 0.0 < m["share"] < 0.25
    assert m["n"] > 500
    assert m["upper_share"] >= m["share"]
    assert m["upper_region"] is not None

def test_coverage_depends_almost_entirely_on_the_top_tier(results):
    """The headline is carried by projects that abandon executed agreements."""
    sens = results["track10_penalty"]["sensitivities"]
    assert sens["all_at_lowest_tier"]["coverage_ratio"] < 0.35
    assert sens["all_at_top_tier"]["coverage_ratio"] > 0.85
    head = results["track10_penalty"]["headline"]["coverage_ratio"]
    assert sens["all_at_lowest_tier"]["coverage_ratio"] < head < sens["all_at_top_tier"]["coverage_ratio"]


def test_the_exemption_materially_reduces_coverage(results):
    """The exemption targets exactly the projects most likely to be leaving."""
    sens = results["track10_penalty"]["sensitivities"]
    assert sens["exempt_25pct"]["coverage_ratio"] < results["track10_penalty"]["headline"]["coverage_ratio"]
    assert sens["exempt_50pct"]["coverage_ratio"] < sens["exempt_25pct"]["coverage_ratio"]


def test_a_committed_upgrade_leaves_the_penalty_far_behind(results):
    sens = results["track10_penalty"]["sensitivities"]["committed_upgrade_treatment"]
    head = results["track10_penalty"]["headline"]
    assert sens["cost_shifted_usd"] > 3 * head["cost_shifted_usd"]
    assert sens["coverage_ratio"] < 0.25


def test_the_instruments_cooperate(results):
    """F13 claimed readiness screening and penalties conflict, and is
    retracted. If this ever reports conflict again, F13's retraction in
    FINDINGS.md has to be revisited rather than quietly reversed."""
    interaction = results["track10_penalty"]["instrument_interaction"]
    assert interaction["earlier_withdrawals_cut_the_shift_by"] > 0.15
    assert interaction["earlier_withdrawals_cut_uncovered_cost_by"] > 0
    assert interaction["levers_cooperate"] is True

def test_the_timing_frontier_is_monotone_in_the_shift(results):
    """Later withdrawals mean more projects are still in the cluster when the
    upgrade is scoped, so the gross shift has to rise."""
    frontier = sorted(results["track10_penalty"]["timing_frontier"],
                      key=lambda r: r["tenure_shift"])
    shifted = [r["cost_shifted_usd"] for r in frontier]
    assert shifted == sorted(shifted)


def test_the_restudy_tier_as_written_needs_no_raise_for_timing(results):
    """The retracted F13 recommended raising the restudy tier to 10%. With
    phase grounded, the tier as written already leaves an earlier withdrawal
    distribution no worse off than today's."""
    fix = results["track10_penalty"]["timing_neutral_early_tier"]
    assert fix["as_written"] == 0.05
    assert fix["lowest_qualifying_tier"] == fix["as_written"]

def test_materiality_is_applied_as_the_rule_states(results):
    """No penalty where the withdrawal did not shift cost onto anyone."""
    import inspect

    src = inspect.getsource(t10.simulate_group)
    assert "(shift > 0)" in src


def test_policy_document_maps_every_modeled_provision():
    from pathlib import Path

    text = (Path(__file__).resolve().parents[1] / "POLICY.md").read_text()
    for phrase in ("materiality", "exemption", "restudy", "20%", "distribution factor"):
        assert phrase.lower() in text.lower(), phrase
    assert "not represented at all" in text.lower()


def test_the_exemption_is_framed_by_the_actual_rules(results):
    """The exemption was once presented as a live threat, then as an upper
    bound; it is now modeled as the actual rules, which excuse few withdrawals.
    The docs must say that, and must keep the record of FERC narrowing it."""
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    findings = " ".join((root / "FINDINGS.md").read_text().split())
    assert "overstates its reach" in findings
    policy = " ".join((root / "POLICY.md").read_text().split())
    assert "declined to count network system upgrade costs" in policy
    sens = results["track10_penalty"]["sensitivities"]
    assert "exempt_25pct" in sens and "exemption_rule_pjm" in sens

def test_policy_records_a_real_instance_of_the_modeled_mechanism():
    """MISO reallocates withheld withdrawal payments pro rata per MW to the
    remaining cluster, which is what track 10 models."""
    from pathlib import Path

    policy = (Path(__file__).resolve().parents[1] / "POLICY.md").read_text()
    assert "MISO" in policy
    assert "pro-rata per MW" in policy or "pro rata per MW" in policy


def test_the_harm_keyed_schedule_is_flat_where_the_rule_escalates(results):
    """F14's central claim, which survived both corrections that moved its
    level from near 10% to near 21%."""
    harm = results["track10_penalty"]["harm_keyed_schedule"]
    assert harm["escalation_as_written"] == 4.0
    assert harm["escalation_in_harm"] < 1.2
    lo, hi = harm["flat_rate_range"]
    assert 0.15 < lo <= hi < 0.30

def test_harm_rates_are_normalized_for_the_attribution_gap(results):
    """Marginal contributions over-count the total shift, so a schedule set at
    the raw rate would over-recover. The normalization has to be applied and
    the raw rate reported alongside."""
    harm = results["track10_penalty"]["harm_keyed_schedule"]
    assert harm["attribution_gap"] > 1.0
    for row in harm["schedule"].values():
        assert row["normalized_rate"] < row["dollar_weighted_rate"]
        assert row["normalized_rate"] == pytest.approx(
            row["dollar_weighted_rate"] / harm["attribution_gap"], rel=1e-6
        )


def test_the_flat_rate_actually_recovers_the_shift(results):
    """Replaces a test that asserted two routes agreed on 10%, which was two
    errors agreeing. This is the check that would have caught it: set every
    tier at the harm-keyed flat rate, apply the rule's materiality test, and
    see whether the shift is recovered."""
    harm = results["track10_penalty"]["harm_keyed_schedule"]
    assert harm["flat_rate_recovers"] == pytest.approx(1.0, abs=0.03)

