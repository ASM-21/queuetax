"""Track tests.

Two kinds live here. Behavioural tests run a track on a regional slice and
check that its logic holds. Pinned tests read results/*.json and fail if a
headline has drifted from what the prose claims, which is the guard that
matters when someone changes a cost assumption and forgets what it touched.
"""

from __future__ import annotations

import numpy as np
import pytest

from queuetax.shared import cost_model
from queuetax.tracks import track1_cluster_vs_serial as t1
from queuetax.tracks import track2_cascade as t2
from queuetax.tracks import track3_readiness as t3
from queuetax.tracks import track4_technology as t4
from queuetax.tracks import track5_cost_hazard as t5
from queuetax.tracks import track6_regional as t6
from queuetax.tracks import track7_independent as t7


# --- track 1 -----------------------------------------------------------------

def test_track1_direction_holds_on_a_regional_slice(small_frame):
    paired = t1.paired_frame(small_frame)
    test = t1.paired_test(paired)
    assert test["share_pays_less_under_cluster"] > test["share_pays_more_under_cluster"]
    assert test["median_delta_usd_moved"] < 0
    assert test["wilcoxon_p"] < 0.01


def test_track1_direction_is_pinned(results):
    """Regression test on the direction of the effect, as track 1 requires."""
    test = results["track1_cluster_vs_serial"]["paired_test_postage_stamp"]
    assert test["share_pays_more_under_cluster"] < 0.25
    assert 0.65 < test["share_pays_less_under_cluster"] < 0.80
    assert test["median_delta_usd_moved"] < 0


def test_track1_direction_holds_under_every_allocation_rule(results):
    for row in results["track1_cluster_vs_serial"]["by_rule"]:
        assert row["share_pays_more_under_cluster"] < 0.25, row["rule"]
        assert row["median_delta_usd_moved"] < 0, row["rule"]


def test_track1_cluster_raises_the_floor_and_cuts_the_tail(results):
    shift = {r["method"]: r for r in results["track1_cluster_vs_serial"]["distribution_shift"]}
    assert shift["cluster"]["p25"] > shift["serial"]["p25"]
    assert shift["cluster"]["p99"] < shift["serial"]["p99"]
    assert shift["cluster"]["share_zero"] < shift["serial"]["share_zero"]


def test_track1_simulated_window_agrees_with_real_cluster_labels(results):
    """The 12-month window is arbitrary; this is the check that it stands in
    fairly for the cluster labels entities actually publish."""
    check = results["track1_cluster_vs_serial"]["real_cluster_check"]
    assert check["available"]
    assert check["same_direction"]
    assert abs(check["share_more_gap"]) < 0.05


def test_track1_system_saving_is_conditional_on_scale_economies(results):
    """The saving is pinned together with the assumption it depends on.

    Track 8 shows the saving nearly vanishes on a linear cost curve, so the
    claim must never be stated without that condition attached.
    """
    saving = results["track1_cluster_vs_serial"]["system_totals"]["cluster_saving_share"]
    assert 0.20 < saving < 0.35
    table = {
        r["exponent"]: r
        for r in results["track8_falsification"]["attacks"]["d_no_scale_economies"]["table"]
    }
    assert table[1.0]["cluster_saving_share"] < 0.10


# --- track 2 -----------------------------------------------------------------

def test_track2_vectorized_shares_match_the_allocation_engine():
    """The cascade reimplements allocation as matrices; it must agree with
    cost_model.allocate on a single draw, or tracks 1 and 2 are not comparable."""
    mw = np.array([30.0, 40.0, 100.0])
    mask = np.array([[True, True, True]])
    for rule in cost_model.RULES:
        vec = t2._shares(mw, mask, 50.0, rule)[0]
        ref = cost_model.allocate(1.0, mw, 50.0, rule=rule)
        assert vec == pytest.approx(ref)


def test_track2_is_deterministic_for_a_given_seed(small_frame):
    cfg = t2.CascadeConfig(n_draws=10)
    a = t2.headline(t2.simulate(small_frame, cfg))
    b = t2.headline(t2.simulate(small_frame, cfg))
    assert a == b


def test_track2_sunk_cost_rule_is_the_definitional_lower_bound(small_frame):
    groups = t2.simulate(small_frame, t2.CascadeConfig(n_draws=10))
    head = t2.headline(groups)
    assert head["weighted_inflation_sunk_stays"] == pytest.approx(1.0)
    assert head["weighted_inflation_restudy"] > 1.0
    assert head["weighted_inflation_follows_upgrade"] > head["weighted_inflation_restudy"]


def test_track2_headline_is_pinned(results):
    head = results["track2_cascade"]["headline"]
    assert 1.7 < head["weighted_inflation_follows_upgrade"] < 2.2
    assert 1.05 < head["weighted_inflation_restudy"] < 1.35
    assert 0.55 < head["stranded_share_of_initial"] < 0.75
    assert head["n_groups"] > 5_000


def test_track2_cascade_grows_with_queue_depth(results):
    rows = results["track2_cascade"]["by_queue_depth"]
    by_depth = {r["depth"]: r["weighted_inflation"] for r in rows}
    assert by_depth["2"] < by_depth["5-9"] < by_depth["20+"]


def test_track2_cascade_grows_as_fewer_projects_survive(results):
    rows = sorted(results["track2_cascade"]["by_survivor_share"], key=lambda r: r["bin_mid"])
    infl = [r["weighted_inflation"] for r in rows]
    assert infl[0] > infl[-1]


def test_track2_headline_uses_the_dollar_weighted_statistic(results):
    """Guard against the ratio-of-means trap: the mean of per-group ratios is
    several times larger and must never be the headline."""
    head = results["track2_cascade"]["headline"]
    assert head["mean_of_ratios_follows_upgrade"] > head["weighted_inflation_follows_upgrade"]
    attack = results["track8_falsification"]["attacks"]["f_statistic_choice"]
    assert attack["ratio_of_statistics"] > 2.0


def test_track2_cascade_shrinks_as_scoping_gets_later(results):
    """A structural invariant: the later an upgrade is written down, the more
    projects have already left before anyone owes anything."""
    rows = sorted(results["track2_cascade"]["scope_day_sensitivity"],
                  key=lambda r: r["scope_day"])
    values = [r["weighted_inflation_follows_upgrade"] for r in rows]
    assert values == sorted(values, reverse=True)
    assert values[-1] > 1.2, "the cascade must survive the latest defensible scoping"


def test_track2_scope_day_sits_inside_the_observed_window(results):
    window = results["track0_data"]["observed_milestones"]["scoping_window_days"]
    assert window[0] <= results["track2_cascade"]["config"]["scope_day"] <= window[1]


def test_track2_monte_carlo_noise_is_negligible(results):
    """If seed spread approached the size of the effects being measured, every
    sensitivity in this repo would be noise."""
    unc = results["track2_cascade"]["seed_uncertainty"]
    assert unc["spread_share_of_mean"] < 0.02
    scope = results["track2_cascade"]["scope_day_sensitivity"]
    effect = max(r["weighted_inflation_follows_upgrade"] for r in scope) - min(
        r["weighted_inflation_follows_upgrade"] for r in scope
    )
    assert effect > 20 * unc["std"]


def test_track2_headline_states_what_share_of_the_money_it_covers(results):
    """Single-project study groups have no cascade by construction, so the
    headline speaks for the multi-member groups only."""
    cov = results["track2_cascade"]["dollar_coverage"]
    assert 0.5 < cov["share_of_upgrade_dollars_multi_member"] < 0.9
    # More than half the money sits in groups larger than the median group.
    assert (
        cov["share_of_upgrade_dollars_multi_member"]
        > cov["share_of_groups_multi_member"]
    )


# --- track 3 -----------------------------------------------------------------

def test_track3_fit_uses_no_deprecated_scikit_learn_argument(small_frame):
    """Passing ``C`` warns from scikit-learn 1.10 and fails from 1.14, which
    would stop the whole pipeline at track 3."""
    import warnings

    with warnings.catch_warnings():
        warnings.simplefilter("error", FutureWarning)
        fit = t3.fit_readiness(small_frame)
    assert 0.5 < fit["auc_out_of_sample"] <= 1.0


def test_track3_readiness_signal_is_fitted_out_of_sample(results):
    fit = results["track3_readiness"]["readiness_fit"]
    assert fit["auc_out_of_sample"] < fit["auc_in_sample"]
    assert 0.55 < fit["auc_out_of_sample"] < 0.70
    assert fit["calibration_through"] < fit["evaluation_from"]


def test_track3_null_signal_does_not_move_the_primary_metric(results):
    check = results["track3_readiness"]["circularity_check"]
    assert check["passes"]
    assert abs(check["noise_waste_change"]) < abs(check["real_waste_change"]) / 2


def test_track3_median_completion_time_is_marked_unreliable(results):
    """The null moves the median nearly as much as the signal does, so the
    repo must keep saying so wherever the median appears."""
    check = results["track3_readiness"]["circularity_check"]
    assert check["median_metric_is_unreliable"]
    assert abs(check["signal_minus_noise_days"]) < abs(check["real_improvement_days"]) / 2


def test_track3_study_duration_is_calibrated_to_observed_completions(results):
    cal = results["track3_readiness"]["study_duration_calibration"]
    assert cal["converged"]
    assert abs(cal["simulated_median_days"] - cal["observed_median_days"]) < 20
    assert cal["observed_n"] > 500


def test_track3_primary_metric_does_not_depend_on_the_calibrated_duration(small_frame):
    """The calibration fixes the LEVEL of completion times. If it moved the
    primary metric, the calibration would be smuggling in the answer."""
    fit = t3.fit_readiness(small_frame, 2014, 2015)
    ev = small_frame.set_index("project_id").loc[fit["evaluation_ids"]].reset_index()
    ev["request_day"] = (ev["q_date"] - ev["q_date"].min()).dt.days.astype(float)
    waste = []
    for base in (540.0, 1200.0):
        cfg = t3.QueueServiceConfig(base_study_days=base)
        run = t3.simulate_policy(ev, fit["p_withdraw"], fit["p_withdraw"], cfg, "frfs",
                                 rng=np.random.default_rng(7))
        waste.append(run["early_cycle_waste_share"])
    assert waste[0] == pytest.approx(waste[1])


def test_track3_both_policies_face_the_same_population(small_frame):
    cfg = t3.QueueServiceConfig()
    fit = t3.fit_readiness(small_frame, 2014, 2015)
    ev = small_frame.set_index("project_id").loc[fit["evaluation_ids"]].reset_index()
    ev["request_day"] = (ev["q_date"] - ev["q_date"].min()).dt.days.astype(float)
    a = t3.simulate_policy(ev, fit["p_withdraw"], fit["p_withdraw"], cfg, "fcfs",
                           rng=np.random.default_rng(1))
    b = t3.simulate_policy(ev, fit["p_withdraw"], fit["p_withdraw"], cfg, "frfs",
                           rng=np.random.default_rng(1))
    assert a["n_completed"] == b["n_completed"]


# --- track 4 -----------------------------------------------------------------

def test_track4_within_cluster_rule_swing_is_negligible(results):
    """Rules coincide at a saturated locus, so this null is expected and its
    arithmetic reason is pinned in test_cost_model."""
    test = results["track4_technology"]["interaction_test"]
    assert test["f_pvalue"] > 0.05
    assert abs(results["track4_technology"]["spread_usd_per_kw"]) < 25


def test_track4_regime_change_is_not_technology_neutral(results):
    test = results["track4_technology"]["regime_interaction_test"]
    assert test["f_pvalue"] < 0.01
    assert test["spread_usd_per_kw"] > 50
    by_tech = {r["technology"]: r["mean_swing_usd_per_kw"] for r in test["by_technology"]}
    assert by_tech["Solar"] < by_tech["Gas"]


def test_track4_standard_errors_are_clustered_by_locus(results):
    test = results["track4_technology"]["regime_interaction_test"]
    assert test["n_loci"] > 1_000
    assert test["n_loci"] < test["n"]


# --- track 5 -----------------------------------------------------------------

def test_track5_negative_control_passes(results):
    """If modeled cost predicts real withdrawal, the cost model is leaking
    outcome information and tracks 1, 2, 4 and 6 are all contaminated."""
    nc = results["track5_cost_hazard"]["negative_control"]
    assert nc["passes"]
    assert nc["ci_covers_one"]
    assert abs(nc["cost_hazard_ratio_per_doubling"] - 1.0) < 0.05


def test_track5_real_hazard_ratios_come_from_real_covariates_only(results):
    cox = results["track5_cost_hazard"]["cox_real_covariates"]
    assert "log2_cost_per_kw" not in cox["hazard_ratios"]
    assert cox["hazard_ratios"]["region_ERCOT"] < 1.0
    assert cox["n_events"] > 5_000


def test_track5_coupling_is_labelled_as_implied_not_measured(results):
    coupling = results["track5_cost_hazard"]["implied_coupling"]
    assert coupling["is_simulated_branch"]
    assert coupling["solved"]
    assert coupling["implied_odds_ratio_per_doubling"] > 1.0
    # Exposure alone explains almost none of LBNL's observed cost gap.
    assert coupling["share_of_gap_from_exposure_alone"] < 0.10


def test_track5_only_uses_regions_that_report_withdrawal_dates(results, full_frame):
    regions = set(results["track5_cost_hazard"]["regions_with_reported_timing"])
    assert "NYISO" not in regions and "SPP" not in regions
    assert {"PJM", "CAISO", "ERCOT", "MISO", "ISO-NE"} == regions


# --- track 6 -----------------------------------------------------------------

def test_track6_cascade_appears_in_every_region(results):
    gen = results["track6_regional"]["generality"]
    assert gen["all_regions_above_one"]
    assert gen["n_regions"] == 9


def test_track6_pjm_is_not_the_worst_case(results):
    """The atlas lesson: check whether the headline region is representative
    before generalizing from it."""
    gen = results["track6_regional"]["generality"]
    rank, n = gen["pjm_rank_of_n"]
    assert 1 < rank <= n
    assert gen["spread_ratio"] < 2.0


def test_track6_cascade_tracks_the_regional_withdrawal_rate(results):
    gen = results["track6_regional"]["generality"]
    assert gen["pearson_r_with_withdrawal_rate"] > 0.6
    assert gen["pearson_p"] < 0.05


def test_track6_borrowed_timing_regions_are_flagged(results):
    borrowed = set(results["track6_regional"]["regions_with_borrowed_timing"])
    assert {"NYISO", "SPP", "West", "Southeast"} == borrowed
    for row in results["track6_regional"]["table"]:
        assert isinstance(row["timing_borrowed"], bool)


# --- track 7 -----------------------------------------------------------------

def test_track2_reproduces_independently(results):
    """The cross-validation test. A disagreement here is a finding, not a bug
    to be quietly fixed."""
    payload = results["track7_independent"]
    assert payload["agree"]
    for name, gap in payload["gaps"].items():
        assert gap["within_tolerance"], name
        assert gap["relative_gap"] < 0.03, name


def test_track7_engine_does_not_import_the_shared_allocation_engine():
    """Independence is a property of the source, so it is checked there."""
    import inspect

    src = inspect.getsource(t7)
    assert "from ..shared.cost_model" not in src
    assert "cost_model.allocate" not in src


def test_track7_finds_the_same_study_groups(results):
    payload = results["track7_independent"]
    assert payload["independent"]["n_groups"] == payload["track2"]["n_groups"]


# --- track 8 -----------------------------------------------------------------

def test_track8_records_every_attack(results):
    payload = results["track8_falsification"]
    assert payload["n_attacks"] == 10
    for name, attack in payload["attacks"].items():
        assert "attack" in attack and "metric" in attack, name
        assert "survived" in attack, name


def test_track8_wider_window_does_not_flip_track1(results):
    attack = results["track8_falsification"]["attacks"]["a_wider_cluster_window"]
    assert attack["direction_held"]
    assert attack["attacked"] < 0.5


def test_track8_cascade_survives_wide_socialization(results):
    attack = results["track8_falsification"]["attacks"]["b_wide_socialization"]
    assert attack["attacked"] > 1.2


def test_track8_cascade_survives_the_lowest_defensible_withdrawal_rate(results):
    attack = results["track8_falsification"]["attacks"]["e_withdrawal_assumptions"]
    assert attack["attacked"] > 1.2
    assert attack["attacked"] < attack["baseline"]


def test_track8_cascade_survives_scoping_at_the_observed_agreement_date(results):
    attack = results["track8_falsification"]["attacks"]["g_scope_at_observed_agreement"]
    assert attack["attacked"] > 1.2
    assert attack["attacked"] < attack["baseline"]
    lo, hi = attack["range_across_window"]
    assert hi / lo < 1.6, "the scoping window must not swing the headline by more than 60%"


def test_track8_cascade_is_insensitive_to_the_headroom_guess(results):
    """Headroom is the least anchored number in the cost model, so the cascade
    had better not depend on it."""
    table = results["track8_falsification"]["attacks"]["h_locus_headroom"]["table"]
    values = [r["cascade_follows_upgrade"] for r in table]
    assert (max(values) - min(values)) / min(values) < 0.05


def test_track8_narrower_locus_shrinks_coverage_more_than_the_cascade(results):
    """The size of the cascade and the share of the system it speaks for are
    different quantities, and a narrower shared constraint separates them."""
    attack = results["track8_falsification"]["attacks"]["i_narrower_locus"]
    cascade_drop = 1 - attack["attacked"] / attack["baseline"]
    coverage_drop = 1 - attack["attacked_dollar_coverage"] / attack["baseline_dollar_coverage"]
    assert attack["attacked"] > 1.2
    assert coverage_drop > 2 * cascade_drop


def test_track8_cascade_survives_correlated_withdrawals(results):
    """Heidari (2026) shows withdrawals cluster; independence was this repo's
    unexamined default, so the assumption is swept rather than assumed."""
    attack = results["track8_falsification"]["attacks"]["j_correlated_withdrawals"]
    table = {r["correlation"]: r for r in attack["table"]}
    assert attack["attacked"] > 1.2
    # Clustering shrinks the survivor cascade: groups where everyone leaves
    # strand their cost instead of shifting it.
    assert table[0.4]["cascade_follows_upgrade"] < table[0.0]["cascade_follows_upgrade"]
    # The copula must not move the marginal withdrawal rate it was calibrated to.
    assert table[0.4]["mean_survivor_mw_share"] == pytest.approx(
        table[0.0]["mean_survivor_mw_share"], abs=0.01
    )


def test_track8_now_records_ten_attacks(results):
    assert results["track8_falsification"]["n_attacks"] == 10
