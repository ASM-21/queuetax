"""Track 4 -- allocation method vs technology mix.

Question: does participant-funded versus postage-stamp cost allocation
systematically favour certain technology types, given their different network
upgrade footprints?

Cost allocation rules are usually defended as technology-neutral. That defence
is about the RULE, not about outcomes, so the test has to be an interaction:
not "do solar projects pay more" (they might, for reasons that have nothing to
do with the rule), but "does switching rules move solar and gas by different
amounts".

The design fact that makes this test meaningful: the cost model contains no
technology term. Two projects of the same size at the same locus in the same
cluster get the same dollars whether they are gas or solar. Any technology
gradient found here is therefore produced by real siting, real project size
and real queue position inside real clusters, not by an assumption about
technology.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from ..shared.cost_model import RULES, run_study
from ..shared.costgen import DEFAULT_PARAMS, CostParams


def cost_by_rule(df: pd.DataFrame, params: CostParams = DEFAULT_PARAMS) -> pd.DataFrame:
    """Per-project network cost per kW under every allocation rule."""
    frames = []
    for rule in RULES:
        res = run_study(df, method="cluster", rule=rule, params=params)
        a = res.assignments[
            ["project_id", "technology", "region", "mw", "locus", "q_year", "group_key",
             "network_cost_usd", "network_per_kw"]
        ].copy()
        a["rule"] = rule
        frames.append(a)
    return pd.concat(frames, ignore_index=True)


def technology_table(long: pd.DataFrame) -> pd.DataFrame:
    """Assigned network cost per kW by technology under each rule."""
    tab = (
        long.groupby(["technology", "rule"])
        .agg(
            n=("project_id", "size"),
            mean_per_kw=("network_per_kw", "mean"),
            median_per_kw=("network_per_kw", "median"),
            share_zero=("network_cost_usd", lambda s: float((s == 0).mean())),
            total_usd=("network_cost_usd", "sum"),
            total_mw=("mw", "sum"),
        )
        .reset_index()
    )
    tab["dollar_weighted_per_kw"] = tab["total_usd"] / (tab["total_mw"] * 1000.0)
    return tab


def rule_swing(long: pd.DataFrame) -> pd.DataFrame:
    """How much each technology's bill moves when the rule changes.

    Positive = participant funding costs that technology more than postage
    stamping does. Reported in $/kW so a 3 MW project and a 900 MW project are
    on the same axis.
    """
    wide = long.pivot_table(
        index=["project_id", "technology", "region", "mw", "locus"],
        columns="rule",
        values="network_per_kw",
    ).reset_index()
    wide["swing_pf_minus_ps"] = wide["participant_funded"] - wide["postage_stamp"]
    wide["swing_hybrid_minus_ps"] = wide["hybrid"] - wide["postage_stamp"]
    return wide


def interaction_test(wide: pd.DataFrame) -> dict:
    """Is the rule swing technology-conditional?

    OLS of the per-project swing on technology dummies, standard errors
    clustered by locus because projects at the same locus share a cost draw
    and a study group, so treating them as independent would overstate
    significance. The reported test is the joint F-test on the technology
    dummies, which is the interaction term the question is actually about; the
    per-technology coefficients say which way each one moves.
    """
    import statsmodels.formula.api as smf

    d = wide.dropna(subset=["swing_pf_minus_ps"]).copy()
    d["tech"] = pd.Categorical(d["technology"])
    model = smf.ols("swing_pf_minus_ps ~ C(tech)", data=d).fit(
        cov_type="cluster", cov_kwds={"groups": d["locus"]}
    )
    terms = [t for t in model.model.exog_names if t.startswith("C(tech)")]
    f_test = model.f_test(" = 0, ".join(terms) + " = 0") if terms else None
    coefs = {
        name.replace("C(tech)[T.", "").rstrip("]"): float(model.params[name]) for name in terms
    }
    return {
        "n": int(len(d)),
        "n_loci": int(d["locus"].nunique()),
        "intercept_usd_per_kw": float(model.params["Intercept"]),
        "coefficients_usd_per_kw": coefs,
        "f_stat": float(np.squeeze(f_test.statistic)) if f_test is not None else np.nan,
        "f_pvalue": float(np.squeeze(f_test.pvalue)) if f_test is not None else np.nan,
        "r_squared": float(model.rsquared),
        "reference_technology": str(sorted(d["technology"].unique())[0]),
    }


def mechanism(df: pd.DataFrame, long: pd.DataFrame) -> dict:
    """Why a technology-neutral rule can still land unevenly.

    Participant funding charges whoever crosses the locus capacity threshold.
    Two real, observable things then decide who pays: how big projects are and
    where they sit in their cluster's queue order. Both differ by technology
    in the actual queue, and neither is an assumption of the cost model.
    """
    d = df.copy()
    d["order_in_group"] = d.groupby("cluster_key")["q_date"].rank(method="first")
    d["group_size"] = d.groupby("cluster_key")["project_id"].transform("size")
    d["rel_position"] = np.where(
        d["group_size"] > 1, (d["order_in_group"] - 1) / (d["group_size"] - 1), 0.5
    )
    by_tech = (
        d.groupby("technology")
        .agg(
            n=("project_id", "size"),
            median_mw=("mw", "median"),
            mean_rel_position=("rel_position", "mean"),
            mean_group_size=("group_size", "mean"),
            median_locus_headroom=("locus_headroom_mw", "median"),
        )
        .reset_index()
    )
    zero_share = (
        long[long["rule"] == "participant_funded"]
        .groupby("technology")["network_cost_usd"]
        .apply(lambda s: float((s == 0).mean()))
        .rename("share_paying_zero_participant_funded")
        .reset_index()
    )
    return by_tech.merge(zero_share, on="technology").to_dict("records")


def regime_swing(df: pd.DataFrame, params: CostParams = DEFAULT_PARAMS) -> pd.DataFrame:
    """Serial participant funding versus cluster postage stamping, per project.

    The within-cluster rule swing above turns out to be near zero for an
    arithmetic reason: once a locus is saturated, every member of a study group
    sits entirely above the free headroom, so "pay for the capacity you pushed
    past the limit" and "pay pro rata by capacity" are the same number. The
    rules only diverge for the one group that straddles the threshold.

    The comparison that is not degenerate, and is the one Order 2023 actually
    made, is between regimes: serial study where the project that crosses the
    threshold is studied alone and pays for its own upgrade, versus cluster
    study where a jointly sized upgrade is socialized across the group. That is
    what this function measures, per project, in $/kW.
    """
    serial = run_study(df, method="serial", rule="participant_funded", params=params)
    cluster = run_study(df, method="cluster", rule="postage_stamp", params=params)
    s = serial.assignments[["project_id", "technology", "region", "mw", "locus",
                            "network_per_kw"]].rename(columns={"network_per_kw": "serial_per_kw"})
    c = cluster.assignments[["project_id", "network_per_kw"]].rename(
        columns={"network_per_kw": "cluster_per_kw"}
    )
    out = s.merge(c, on="project_id", validate="one_to_one")
    out["regime_swing_per_kw"] = out["cluster_per_kw"] - out["serial_per_kw"]
    return out


def regime_interaction_test(regime: pd.DataFrame) -> dict:
    """Does the serial-to-cluster regime change land differently by technology?"""
    import statsmodels.formula.api as smf

    d = regime.dropna(subset=["regime_swing_per_kw"]).copy()
    d["tech"] = pd.Categorical(d["technology"])
    model = smf.ols("regime_swing_per_kw ~ C(tech)", data=d).fit(
        cov_type="cluster", cov_kwds={"groups": d["locus"]}
    )
    terms = [t for t in model.model.exog_names if t.startswith("C(tech)")]
    f_test = model.f_test(" = 0, ".join(terms) + " = 0")
    by_tech = (
        d.groupby("technology")["regime_swing_per_kw"]
        .agg(["size", "mean", "median"])
        .rename(columns={"size": "n", "mean": "mean_swing_usd_per_kw",
                         "median": "median_swing_usd_per_kw"})
        .reset_index()
        .sort_values("mean_swing_usd_per_kw")
    )
    return {
        "n": int(len(d)),
        "n_loci": int(d["locus"].nunique()),
        "coefficients_usd_per_kw": {
            name.replace("C(tech)[T.", "").rstrip("]"): float(model.params[name])
            for name in terms
        },
        "f_stat": float(np.squeeze(f_test.statistic)),
        "f_pvalue": float(np.squeeze(f_test.pvalue)),
        "reference_technology": str(sorted(d["technology"].unique())[0]),
        "by_technology": by_tech.to_dict("records"),
        "spread_usd_per_kw": float(
            by_tech["mean_swing_usd_per_kw"].max() - by_tech["mean_swing_usd_per_kw"].min()
        ),
    }


def run(df: pd.DataFrame, params: CostParams = DEFAULT_PARAMS) -> dict:
    long = cost_by_rule(df, params=params)
    wide = rule_swing(long)
    tab = technology_table(long)
    swing_by_tech = (
        wide.groupby("technology")["swing_pf_minus_ps"]
        .agg(["size", "mean", "median"])
        .rename(columns={"size": "n", "mean": "mean_swing_usd_per_kw",
                         "median": "median_swing_usd_per_kw"})
        .reset_index()
        .sort_values("mean_swing_usd_per_kw")
    )
    regime = regime_swing(df, params=params)
    return {
        "technology_table": tab.to_dict("records"),
        "swing_by_technology": swing_by_tech.to_dict("records"),
        "interaction_test": interaction_test(wide),
        "regime_interaction_test": regime_interaction_test(regime),
        "mechanism": mechanism(df, long),
        "spread_usd_per_kw": float(
            swing_by_tech["mean_swing_usd_per_kw"].max()
            - swing_by_tech["mean_swing_usd_per_kw"].min()
        ),
    }
