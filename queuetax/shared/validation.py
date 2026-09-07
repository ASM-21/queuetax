"""Held-out validation of the cost model against published aggregates.

Only two numbers were used to fit the cost model: the pooled median and mean
assigned cost per kW for PJM requests entering 2020 or later. Everything in
this module is a published figure that the fit never saw, so each one is a
chance for the model to be caught being wrong.

That is the point. A modeled cost distribution can be made to look plausible;
what makes it usable is a list of independent facts it either reproduces or
does not, published alongside the results rather than discovered by a reader.
Failures here are NOT re-fitted, because fitting a held-out target destroys the
only thing it was useful for.

Targets, all from Berkeley Lab publications and summaries:

    network share      network upgrades are 70-85% of total interconnection
                       cost, depending on the subset (PJM complete: $71/kW of
                       $84/kW; recently withdrawn projects: about 70%; solar
                       across six queues: about 75%)
    point of interconnection cost
                       typically below $50/kW for solar and storage
    size gradient      solar network upgrade cost per kW falls with project
                       size, from about $300/kW under 25 MW to about $200/kW
                       above 400 MW, a ratio near 0.67
    regional ordering  PJM costs exceed SPP costs (complete projects: $84/kW
                       against $57/kW)

Two further published facts are NOT testable here and are reported as such
rather than quietly skipped: anything conditioned on project status (95% of
complete PJM projects under $200/kW, withdrawn projects at $599/kW) cannot be
checked against a cost model that is deliberately blind to outcomes.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .cost_model import run_study
from .costgen import DEFAULT_PARAMS, CostParams

#: Published values, with the range where the source gives one.
TARGETS = {
    "network_share_of_total": (0.70, 0.85),
    "poi_cost_p75_usd_per_kw": (0.0, 50.0),
    "size_gradient_ratio": (0.55, 0.80),  # >400 MW cost per kW over <25 MW
    "pjm_over_spp": (1.0, np.inf),
}

SIZE_BINS = [0, 25, 100, 400, 10**9]
SIZE_LABELS = ["<25", "25-100", "100-400", ">400"]


def _verdict(value: float, bounds: tuple[float, float]) -> str:
    lo, hi = bounds
    if lo <= value <= hi:
        return "pass"
    # Within a tenth of the band counts as a near miss rather than a failure,
    # since the published figures are themselves rounded aggregates.
    span = (hi - lo) if np.isfinite(hi) else max(abs(lo), 1.0)
    if lo - 0.1 * span <= value <= hi + 0.1 * span:
        return "near miss"
    return "fail"


def implied_scale_exponent(assignments: pd.DataFrame, target_ratio: float = 0.67) -> float:
    """What cost-curve exponent would reproduce the published size gradient.

    Cost per kW scales as capacity to the power (exponent - 1), so the observed
    ratio between the largest and smallest size bins pins the exponent directly.
    Reported because it is actionable: if the published gradient is right, the
    repo's 0.70 is too steep, and track 8's exponent sweep already says what
    that costs the cluster-saving claim.
    """
    a = assignments.copy()
    a["bin"] = pd.cut(a["mw"], bins=SIZE_BINS, labels=SIZE_LABELS, right=False)
    medians = a.groupby("bin", observed=True)["mw"].median()
    capacity_ratio = float(medians[">400"] / medians["<25"])
    return float(1.0 + np.log(target_ratio) / np.log(capacity_ratio))


def scorecard(df: pd.DataFrame, params: CostParams = DEFAULT_PARAMS) -> dict:
    """Run every held-out check and report pass, near miss, or fail."""
    res = run_study(df, method="cluster", rule="postage_stamp", params=params)
    a = res.assignments.copy()
    a["poi_per_kw"] = a["poi_cost_usd"] / (a["mw"] * 1000.0)
    a["bin"] = pd.cut(a["mw"], bins=SIZE_BINS, labels=SIZE_LABELS, right=False)

    network_share = float(a["network_cost_usd"].sum() / a["total_cost_usd"].sum())
    poi_p75 = float(a["poi_per_kw"].quantile(0.75))

    by_size = a.groupby("bin", observed=True).apply(
        lambda d: d["network_cost_usd"].sum() / (d["mw"].sum() * 1000.0), include_groups=False
    )
    size_ratio = float(by_size[">400"] / by_size["<25"])

    recent = a[a["q_year"] >= 2020]
    by_region = recent.groupby("region").apply(
        lambda d: d["total_cost_usd"].sum() / (d["mw"].sum() * 1000.0), include_groups=False
    )
    pjm_over_spp = float(by_region["PJM"] / by_region["SPP"])

    checks = {
        "network_share_of_total": {
            "value": network_share,
            "target": TARGETS["network_share_of_total"],
            "verdict": _verdict(network_share, TARGETS["network_share_of_total"]),
            "source": "LBNL: network upgrades are 70-85% of total interconnection cost",
            "reading": (
                "The model puts slightly more weight on network upgrades and less "
                "on direct-assignment facilities than the published split. It does "
                "not change any allocation result, because the direct-assignment "
                "portion is charged identically under every rule and methodology."
            ),
        },
        "poi_cost_p75_usd_per_kw": {
            "value": poi_p75,
            "target": TARGETS["poi_cost_p75_usd_per_kw"],
            "verdict": _verdict(poi_p75, TARGETS["poi_cost_p75_usd_per_kw"]),
            "source": "LBNL: point-of-interconnection costs for solar and storage typically below $50/kW",
        },
        "size_gradient_ratio": {
            "value": size_ratio,
            "target": TARGETS["size_gradient_ratio"],
            "verdict": _verdict(size_ratio, TARGETS["size_gradient_ratio"]),
            "source": "LBNL: solar network upgrade cost about $300/kW under 25 MW against about $200/kW above 400 MW",
            "implied_exponent": implied_scale_exponent(a),
            "repo_exponent": params.exponent,
            "caveat": (
                "The published gradient is for solar network upgrade costs and "
                "bundles real effects beyond pure scale economics, so reading an "
                "exponent straight off it is one interpretation, not a "
                "measurement of the cost curve. It is enough to say the repo's "
                "0.70 is steeper than the data suggests, which is why the "
                "cluster-saving claim is stated as a range rather than a point."
            ),
            "reading": (
                "The model's economies of scale are steeper than the published "
                "gradient, so it flatters large projects. The published gradient "
                "implies an exponent near the implied_exponent value rather than "
                "the repo's 0.70, and track 8's exponent sweep shows what that "
                "costs: the cascade barely moves, but cluster study's system-wide "
                "saving mostly disappears."
            ),
        },
        "pjm_over_spp": {
            "value": pjm_over_spp,
            "target": TARGETS["pjm_over_spp"],
            "verdict": _verdict(pjm_over_spp, TARGETS["pjm_over_spp"]),
            "source": "LBNL: PJM complete-project costs $84/kW against SPP $57/kW",
        },
    }

    not_testable = {
        "status_conditional_costs": (
            "Published figures conditioned on project status (95% of complete PJM "
            "projects under $200/kW, withdrawn projects at $599/kW mean) cannot be "
            "checked here. The cost model is deliberately blind to outcomes, so it "
            "cannot produce a status gradient at all. Track 5 measures what "
            "coupling would be needed to produce one instead."
        ),
        "cost_escalation_over_time": (
            "The model predicts a decline in cost per kW from the 2000s to the "
            "2020s where Berkeley Lab observes roughly a doubling. This check was "
            "held out during calibration and failed; it is recorded in "
            "FALSIFICATION.md and bounds what the repo can be used for."
        ),
    }

    verdicts = [c["verdict"] for c in checks.values()]
    return {
        "checks": checks,
        "not_testable": not_testable,
        "n_checks": len(checks),
        "n_pass": verdicts.count("pass"),
        "n_near_miss": verdicts.count("near miss"),
        "n_fail": verdicts.count("fail"),
        "by_size_usd_per_kw": {str(k): float(v) for k, v in by_size.items()},
        "by_region_usd_per_kw_2020plus": {str(k): float(v) for k, v in by_region.items()},
    }
