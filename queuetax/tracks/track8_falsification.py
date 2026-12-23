"""Track 8 -- adversarial falsification.

Question: can the headlines be broken by reasonable modeling choices that were
not made the first time?

Each attack below is a choice a careful reviewer could have made instead. The
attack runs the same pipeline with that choice substituted and reports what
happened to the number. Attacks that fail to break anything are reported with
the same prominence as attacks that succeed; an attack that does break a claim
rescopes the claim rather than being quietly dropped.

The output feeds FALSIFICATION.md, which is the honest record of what survived.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from ..shared import ingest
from ..shared.schema import as_text
from ..shared.costgen import DEFAULT_PARAMS, CostParams
from . import track1_cluster_vs_serial as t1
from . import track2_cascade as t2
from . import track3_readiness as t3

DEFAULT_DRAWS = 60


def attack_wider_cluster_window(
    df: pd.DataFrame, params: CostParams = DEFAULT_PARAMS, factor: int = 2
) -> dict:
    """(a) Double the cluster window and recheck track 1's direction.

    The 12-month window is an arbitrary modeling choice, and track 1's result
    is a statement about what clustering does. If doubling the window flips who
    pays more, the result belongs to the window rather than to clustering.
    """
    base = t1.paired_test(t1.paired_frame(df, params=params))
    wide = df.copy()
    wide["cluster_key"] = ingest.assign_cluster_windows(wide, window_months=12 * factor)
    attacked = t1.paired_test(t1.paired_frame(wide, params=params))
    return {
        "attack": "cluster window doubled to %d months" % (12 * factor),
        "metric": "share of projects paying more under cluster study",
        "baseline": base["share_pays_more_under_cluster"],
        "attacked": attacked["share_pays_more_under_cluster"],
        "baseline_median_delta_usd": base["median_delta_usd_moved"],
        "attacked_median_delta_usd": attacked["median_delta_usd_moved"],
        "direction_held": bool(
            np.sign(base["median_delta_usd_moved"]) == np.sign(attacked["median_delta_usd_moved"])
        ),
        "survived": bool(
            np.sign(base["median_delta_usd_moved"]) == np.sign(attacked["median_delta_usd_moved"])
            and attacked["share_pays_more_under_cluster"] < 0.5
        ),
    }


def attack_wide_socialization(
    df: pd.DataFrame, params: CostParams = DEFAULT_PARAMS, n_draws: int = DEFAULT_DRAWS
) -> dict:
    """(b) Socialize upgrades across the provider's whole queue, not the cluster.

    Track 2 assumes the people who inherit a withdrawn project's share are the
    other members of its study group. A tariff can instead spread network
    upgrade cost across every project the provider is studying in that window.
    If the cascade disappears under that rule, "who pays" was an artifact of
    the narrow grouping.
    """
    wide = df.copy()
    months = (wide["q_date"].dt.year - 2000) * 12 + (wide["q_date"].dt.month - 1)
    wide["wide_key"] = wide["entity"] + " | W" + (months // 12).astype(int).astype(str)
    # A locus-wide pool: the group is the provider-window, and the headroom that
    # matters is the provider's, so loci are pooled to the provider level too.
    wide["locus"] = wide["entity"]
    wide["locus_headroom_mw"] = wide.groupby("entity")["locus_headroom_mw"].transform("sum")

    base = t2.headline(t2.simulate(df, t2.CascadeConfig(n_draws=n_draws), params))
    att = t2.headline(
        t2.simulate(wide, t2.CascadeConfig(n_draws=n_draws, group_col="wide_key"), params)
    )
    return {
        "attack": "network upgrade cost socialized across the provider's whole queue window",
        "metric": "dollar-weighted cost inflation for survivors, committed-upgrade rule",
        "baseline": base["weighted_inflation_follows_upgrade"],
        "attacked": att["weighted_inflation_follows_upgrade"],
        "baseline_restudy": base["weighted_inflation_restudy"],
        "attacked_restudy": att["weighted_inflation_restudy"],
        "survived": bool(att["weighted_inflation_follows_upgrade"] > 1.2),
        "note": (
            "Wider socialization spreads the same stranded dollars over more "
            "payers. It changes who is billed, not whether the bill exists."
        ),
    }


def attack_swap_cohorts(df: pd.DataFrame, n_draws: int = 10) -> dict:
    """(c) Swap track 3's calibration and evaluation cohorts.

    If the readiness result only appears when the model is fitted on the early
    cohort and scored on the late one, it is a story about a particular decade
    rather than about readiness.
    """
    base = t3.compare(df, calibration_through=2014, evaluation_from=2015, n_draws=n_draws)
    swapped = t3.compare(df, calibration_through=2012, evaluation_from=2013, n_draws=n_draws)
    return {
        "attack": "calibration and evaluation cohorts moved (2014/2015 -> 2012/2013)",
        "metric": "change in early-cycle capacity wasted on projects that never interconnect",
        "baseline": base["real_signal"]["waste_change_share_points"],
        "attacked": swapped["real_signal"]["waste_change_share_points"],
        "baseline_auc": base["readiness_fit"]["auc_out_of_sample"],
        "attacked_auc": swapped["readiness_fit"]["auc_out_of_sample"],
        "baseline_null": base["noise_signal"]["waste_change_share_points"],
        "attacked_null": swapped["noise_signal"]["waste_change_share_points"],
        "survived": bool(
            swapped["real_signal"]["waste_change_share_points"] < 0
            and abs(swapped["noise_signal"]["waste_change_share_points"])
            < abs(swapped["real_signal"]["waste_change_share_points"]) / 2
        ),
    }


def attack_no_scale_economies(
    df: pd.DataFrame, params: CostParams = DEFAULT_PARAMS, n_draws: int = DEFAULT_DRAWS
) -> dict:
    """(d) Remove the economies of scale in upgrade sizing.

    The 0.7 exponent is why one jointly sized upgrade beats several separate
    ones. At exponent 1.0 the cost curve is linear in capacity and cluster
    study should lose most of its advantage. If track 1's saving survives a
    linear cost curve, it is not coming from the scaling assumption.
    """
    rows = []
    # 0.90 is the exponent implied by Berkeley Lab's published project-size
    # gradient (see shared.validation), so the sweep covers the value the
    # evidence points at, not just the convention and the null.
    for exponent in (0.70, 0.85, 0.90, 1.00):
        p = params.with_(exponent=exponent)
        paired = t1.paired_frame(df, params=p)
        totals = t1.system_totals(paired)
        test = t1.paired_test(paired)
        cfg = t2.CascadeConfig(n_draws=n_draws, exponent_override=exponent)
        head = t2.headline(t2.simulate(df, cfg, params))
        rows.append(
            {
                "exponent": exponent,
                "cluster_saving_share": totals["cluster_saving_share"],
                "share_pays_more_under_cluster": test["share_pays_more_under_cluster"],
                "cascade_follows_upgrade": head["weighted_inflation_follows_upgrade"],
                "cascade_restudy": head["weighted_inflation_restudy"],
            }
        )
    tab = pd.DataFrame(rows)
    linear = tab[tab["exponent"] == 1.0].iloc[0]
    base = tab[tab["exponent"] == 0.70].iloc[0]
    implied = tab[tab["exponent"] == 0.90].iloc[0]
    return {
        "attack": "upgrade cost curve made linear in capacity (exponent 0.7 -> 1.0)",
        "saving_at_implied_exponent": float(implied["cluster_saving_share"]),
        "pays_more_at_implied_exponent": float(implied["share_pays_more_under_cluster"]),
        "metric": "cluster study's system-wide saving, and the cascade",
        "table": tab.to_dict("records"),
        "baseline": float(base["cluster_saving_share"]),
        "attacked": float(linear["cluster_saving_share"]),
        "cascade_baseline": float(base["cascade_follows_upgrade"]),
        "cascade_attacked": float(linear["cascade_follows_upgrade"]),
        "survived": bool(linear["cluster_saving_share"] > 0 and linear["cascade_follows_upgrade"] > 1.2),
    }


def attack_withdrawal_assumptions(
    df: pd.DataFrame, params: CostParams = DEFAULT_PARAMS, n_draws: int = DEFAULT_DRAWS
) -> dict:
    """(e) Push both withdrawal inputs in the direction that shrinks the cascade.

    Later withdrawals would mean more projects leave after scoping, not fewer,
    so the attack that actually threatens the result is the opposite: counting
    still-active mature requests as non-withdrawals, which is the lowest
    defensible withdrawal rate, combined with earlier withdrawal timing so more
    of them land before the upgrade is scoped.
    """
    base = t2.headline(t2.simulate(df, t2.CascadeConfig(n_draws=n_draws), params))
    low = t2.headline(
        t2.simulate(
            df,
            t2.CascadeConfig(
                n_draws=n_draws, probability_basis="all_mature", tenure_shift=0.6
            ),
            params,
        )
    )
    late = t2.headline(
        t2.simulate(df, t2.CascadeConfig(n_draws=n_draws, tenure_shift=1.5), params)
    )
    return {
        "attack": "lowest defensible withdrawal rate plus earlier withdrawal timing",
        "metric": "dollar-weighted cost inflation for survivors, committed-upgrade rule",
        "baseline": base["weighted_inflation_follows_upgrade"],
        "attacked": low["weighted_inflation_follows_upgrade"],
        "late_withdrawals": late["weighted_inflation_follows_upgrade"],
        "survived": bool(low["weighted_inflation_follows_upgrade"] > 1.2),
    }


def attack_statistic_choice(
    df: pd.DataFrame, params: CostParams = DEFAULT_PARAMS, n_draws: int = DEFAULT_DRAWS
) -> dict:
    """(f) Report the cascade as a mean of per-group ratios instead.

    Not an attack on the model, an attack on the summary. The mean of ratios is
    the statistic a reader would expect from the phrase "average cost
    inflation", and it is several times larger, because groups whose survivors
    held almost none of the initial cost produce enormous ratios while carrying
    almost no dollars. Recorded here so nobody can quote the bigger number as
    though the repo supported it.
    """
    groups = t2.simulate(df, t2.CascadeConfig(n_draws=n_draws), params)
    head = t2.headline(groups)
    return {
        "attack": "summarize the cascade as a mean of per-group ratios",
        "metric": "reported cost inflation, committed-upgrade rule",
        "baseline": head["weighted_inflation_follows_upgrade"],
        "attacked": head["mean_of_ratios_follows_upgrade"],
        "median_group": head["median_group_inflation_follows_upgrade"],
        "ratio_of_statistics": float(
            head["mean_of_ratios_follows_upgrade"] / head["weighted_inflation_follows_upgrade"]
        ),
        "survived": True,
        "note": (
            "The headline uses the dollar-weighted figure. The mean of ratios is "
            "reported here only so the gap between the two is on the record."
        ),
    }


def attack_scope_at_observed_agreement(
    df: pd.DataFrame, params: CostParams = DEFAULT_PARAMS, n_draws: int = DEFAULT_DRAWS
) -> dict:
    """(g) Push the scoping milestone to the observed request-to-agreement median.

    The cascade only counts withdrawals that happen after an upgrade is scoped,
    so the later scoping sits, the smaller it gets. The latest defensible
    placement is the observed median time from request to interconnection
    agreement, at which point costs are contractually firm and the estimate
    that drives withdrawal decisions arrived some time earlier. Running there
    is the strongest honest attack on the headline.
    """
    from ..shared import milestones

    observed = milestones.request_to_agreement(df)
    table = t2.scope_day_sensitivity(
        df, t2.CascadeConfig(n_draws=n_draws), params,
        days=(365.0, 547.0, float(observed["median_days"]), 1100.0),
    )
    base = table[table["scope_day"] == 547.0].iloc[0]
    late = table[table["scope_day"] == float(observed["median_days"])].iloc[0]
    return {
        "attack": "scope upgrades at the observed request-to-agreement median instead of 547 days",
        "metric": "dollar-weighted cost inflation for survivors, committed-upgrade rule",
        "baseline": float(base["weighted_inflation_follows_upgrade"]),
        "attacked": float(late["weighted_inflation_follows_upgrade"]),
        "observed_ia_median_days": float(observed["median_days"]),
        "observed_ia_n": observed["n"],
        "table": table.to_dict("records"),
        "range_across_window": [
            float(table["weighted_inflation_follows_upgrade"].min()),
            float(table["weighted_inflation_follows_upgrade"].max()),
        ],
        "survived": bool(late["weighted_inflation_follows_upgrade"] > 1.2),
        "note": (
            "This is the single most influential assumption in track 2, which "
            "is why the headline is quoted as a range across the whole window "
            "rather than as the 547-day point estimate alone."
        ),
    }


def attack_locus_headroom(
    df: pd.DataFrame, params: CostParams = DEFAULT_PARAMS, n_draws: int = DEFAULT_DRAWS
) -> dict:
    """(h) Halve and double the spare capacity a locus starts with.

    Headroom has no empirical anchor anywhere in this repo; it is the most
    arbitrary structural number in the cost model. If the cascade depends on
    it, the cascade is a statement about a guess.
    """
    rows = []
    for factor in (0.5, 1.0, 2.0):
        p = params.with_(headroom_median_mw=params.headroom_median_mw * factor)
        work = df.copy()
        work["locus_headroom_mw"] = work["locus_headroom_mw"] * factor
        head = t2.headline(t2.simulate(work, t2.CascadeConfig(n_draws=n_draws), p))
        cov = t2.dollar_coverage(work, t2.CascadeConfig(n_draws=n_draws), p)
        rows.append(
            {
                "headroom_factor": factor,
                "cascade_follows_upgrade": head["weighted_inflation_follows_upgrade"],
                "cascade_restudy": head["weighted_inflation_restudy"],
                "share_of_upgrade_dollars_multi_member":
                    cov["share_of_upgrade_dollars_multi_member"],
            }
        )
    tab = pd.DataFrame(rows)
    base = float(tab[tab["headroom_factor"] == 1.0]["cascade_follows_upgrade"].iloc[0])
    return {
        "attack": "locus starting headroom halved and doubled",
        "metric": "dollar-weighted cost inflation for survivors, committed-upgrade rule",
        "baseline": base,
        "attacked": float(tab["cascade_follows_upgrade"].min()),
        "table": tab.to_dict("records"),
        "survived": bool(tab["cascade_follows_upgrade"].min() > 1.2),
    }


def attack_narrower_locus(
    df: pd.DataFrame, params: CostParams = DEFAULT_PARAMS, n_draws: int = DEFAULT_DRAWS
) -> dict:
    """(i) Redefine the shared constraint from county to point of interconnection.

    A study area of transmission provider plus county is a proxy. If the real
    electrical locus is narrower, far fewer projects share an upgrade and the
    cascade should cover much less of the money even if its size holds. This
    attack measures both.
    """
    narrow = df.copy()
    poi = narrow["poi_name"].replace({"nan": None, "": None})
    narrow["locus"] = narrow["entity"] + " | POI:" + as_text(poi.fillna(narrow["county"]))
    months = (narrow["q_date"].dt.year - 2000) * 12 + (narrow["q_date"].dt.month - 1)
    narrow["cluster_key"] = narrow["locus"] + " | W" + (months // 12).astype(int).astype(str)
    from ..shared.costgen import locus_headroom_mw

    headroom = {l: locus_headroom_mw(l, params) for l in narrow["locus"].unique()}
    narrow["locus_headroom_mw"] = narrow["locus"].map(headroom)

    cfg = t2.CascadeConfig(n_draws=n_draws)
    base_head = t2.headline(t2.simulate(df, cfg, params))
    base_cov = t2.dollar_coverage(df, cfg, params)
    att_head = t2.headline(t2.simulate(narrow, cfg, params))
    att_cov = t2.dollar_coverage(narrow, cfg, params)
    return {
        "attack": "study area narrowed from provider-plus-county to point of interconnection",
        "metric": "dollar-weighted cost inflation, and the share of upgrade dollars it covers",
        "baseline": base_head["weighted_inflation_follows_upgrade"],
        "attacked": att_head["weighted_inflation_follows_upgrade"],
        "baseline_dollar_coverage": base_cov["share_of_upgrade_dollars_multi_member"],
        "attacked_dollar_coverage": att_cov["share_of_upgrade_dollars_multi_member"],
        "baseline_groups": base_head["n_groups"],
        "attacked_groups": att_head["n_groups"],
        "survived": bool(att_head["weighted_inflation_follows_upgrade"] > 1.2),
        "note": (
            "The cascade size and the share of the system it speaks for are "
            "different quantities, and a narrower locus moves them differently."
        ),
    }


def attack_correlated_withdrawals(
    df: pd.DataFrame, params: CostParams = DEFAULT_PARAMS, n_draws: int = DEFAULT_DRAWS
) -> dict:
    """(j) Let withdrawals cluster instead of arriving independently.

    Track 2 draws each project's withdrawal independently. Heidari (2026,
    arXiv:2609.10455) shows on the same LBNL data that withdrawals are
    temporally clustered (dispersion indices 5.0 to 102.4) and concentrated
    within technology categories in every region tested, so independence is
    not merely a convenience, it is contradicted.

    The attack imposes within-group correlation through a Gaussian copula,
    which leaves every marginal withdrawal rate exactly where it was measured
    and changes only co-occurrence. The direction is not obvious in advance:
    clustering produces more groups where everyone leaves, which strands cost
    rather than shifting it, and more groups where nobody does.
    """
    rows = []
    for rho in (0.0, 0.2, 0.4):
        head = t2.headline(
            t2.simulate(
                df, t2.CascadeConfig(n_draws=n_draws, withdrawal_correlation=rho), params
            )
        )
        rows.append(
            {
                "correlation": rho,
                "cascade_follows_upgrade": head["weighted_inflation_follows_upgrade"],
                "cascade_restudy": head["weighted_inflation_restudy"],
                "stranded_share": head["stranded_share_of_initial"],
                "mean_survivor_mw_share": head["mean_survivor_mw_share"],
            }
        )
    tab = pd.DataFrame(rows)
    base = float(tab[tab["correlation"] == 0.0]["cascade_follows_upgrade"].iloc[0])
    worst = float(tab["cascade_follows_upgrade"].min())
    return {
        "attack": "withdrawals correlated within study groups (Gaussian copula)",
        "metric": "dollar-weighted cost inflation for survivors, committed-upgrade rule",
        "baseline": base,
        "attacked": worst,
        "table": tab.to_dict("records"),
        "survived": bool(worst > 1.2),
        "source": "Heidari 2026, arXiv:2609.10455",
    }


def run(
    df: pd.DataFrame,
    params: CostParams = DEFAULT_PARAMS,
    n_draws: int = DEFAULT_DRAWS,
    only: tuple[str, ...] | None = None,
) -> dict:
    """Run the harness. `only` runs a subset, so the suite can be split across
    invocations; merge the resulting `attacks` dicts and recount."""
    want = None if only is None else set(only)
    runners = {
        "a_wider_cluster_window": lambda: attack_wider_cluster_window(df, params),
        "b_wide_socialization": lambda: attack_wide_socialization(df, params, n_draws),
        "c_swap_cohorts": lambda: attack_swap_cohorts(df),
        "d_no_scale_economies": lambda: attack_no_scale_economies(df, params, n_draws),
        "e_withdrawal_assumptions": lambda: attack_withdrawal_assumptions(df, params, n_draws),
        "f_statistic_choice": lambda: attack_statistic_choice(df, params, n_draws),
        # The three parameter-sweep attacks run at half the draws: track 2's
        # seed_uncertainty shows Monte Carlo spread is under half a percent of
        # the headline, two orders of magnitude below the effects these sweeps
        # are measuring, so more draws would buy precision nobody needs.
        "g_scope_at_observed_agreement": lambda: attack_scope_at_observed_agreement(
            df, params, max(n_draws // 2, 30)
        ),
        "h_locus_headroom": lambda: attack_locus_headroom(df, params, max(n_draws // 2, 30)),
        "i_narrower_locus": lambda: attack_narrower_locus(df, params, max(n_draws // 2, 30)),
        "j_correlated_withdrawals": lambda: attack_correlated_withdrawals(
            df, params, max(n_draws // 2, 30)
        ),
    }
    attacks = {k: fn() for k, fn in runners.items() if want is None or k in want}
    return summarize(attacks)


def summarize(attacks: dict) -> dict:
    """Wrap an attack dict with its counts, so merged halves recount correctly."""
    return {
        "attacks": attacks,
        "n_attacks": len(attacks),
        "n_survived": int(sum(bool(a.get("survived")) for a in attacks.values())),
    }
