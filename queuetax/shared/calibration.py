"""Refit the cost level for a given scaling exponent.

The cost curve has two parameters that trade off against each other: the
exponent sets how sharply cost per kW falls with upgrade size, and the scale
term sets the overall level. Changing the exponent without refitting the level
changes both at once, which would confound any comparison between exponents.

This module solves the level so the model still hits its calibration target at
whatever exponent it is given, which makes the exponent a clean single-axis
sensitivity: same cost level, different gradient.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .cost_model import run_study
from .costgen import DEFAULT_PARAMS, CostParams

#: The shipped calibration target: pooled median assigned cost per kW for PJM
#: requests entering 2020 or later. It was originally eyeballed from LBNL's
#: per-status figures rather than derived. Derived formally by pooled_target()
#: below, the same inputs give $103.7/kW, so the shipped value is about 6% high
#: against its own stated basis; using the technical brief's withdrawn median
#: instead gives $145.2/kW. tools/anchor_sensitivity.py shows neither gap moves
#: any headline by more than about five percent.
TARGET_MEDIAN_USD_PER_KW = 110.0

#: The companion mean target, used by tools/calibrate_costs.py to fit the tail
#: parameter. Defined here so the two calibration entry points cannot drift.
TARGET_MEAN_USD_PER_KW = 430.0


def _median_for(df: pd.DataFrame, params: CostParams) -> float:
    res = run_study(df, method="cluster", rule="postage_stamp", params=params)
    recent = res.assignments[res.assignments["q_year"] >= 2020]
    return float(recent["cost_per_kw"].median())


def fit_scale_for_exponent(
    df: pd.DataFrame,
    exponent: float,
    target_median: float = TARGET_MEDIAN_USD_PER_KW,
    base: CostParams = DEFAULT_PARAMS,
    tolerance: float = 1.5,
    max_iter: int = 8,
) -> tuple[CostParams, dict]:
    """Solve the scale term so the model hits its calibration target.

    The median moves close to proportionally with the scale term, so a
    multiplicative fixed point converges in a few steps. Fitted on PJM alone,
    as the original calibration was.
    """
    pjm = df[df["region"] == "PJM"]
    scale = base.scale_usd
    history = []
    for _ in range(max_iter):
        params = base.with_(exponent=float(exponent), scale_usd=float(scale))
        median = _median_for(pjm, params)
        history.append({"scale_usd": float(scale), "median_usd_per_kw": float(median)})
        if abs(median - target_median) <= tolerance:
            break
        scale *= target_median / max(median, 1e-6)
    return (
        base.with_(exponent=float(exponent), scale_usd=float(scale)),
        {
            "exponent": float(exponent),
            "target_median_usd_per_kw": float(target_median),
            "fitted_scale_usd": float(scale),
            "achieved_median_usd_per_kw": history[-1]["median_usd_per_kw"],
            "iterations": len(history),
            "converged": bool(abs(history[-1]["median_usd_per_kw"] - target_median) <= tolerance),
        },
    )



#: Berkeley Lab's published PJM figures by request status, real 2022 dollars.
#: The withdrawn median is published two ways: $244/kW in the technical brief
#: (Seel et al. 2023, the primary source) and $156/kW in the Lab's own news
#: summary of it, with the same $599/kW mean. Both are recorded because the
#: discrepancy is real and the choice moves the calibration target.
PUBLISHED_PJM_BY_STATUS = {
    "withdrawn": {"mean": 599.0, "median_brief": 244.0, "median_news": 156.0},
    "active": {"mean": 240.0, "median": 85.0},
    "complete": {"mean": 84.0, "median": 30.0},
}

#: PJM queue status shares used to weight the statuses into one pooled target.
PJM_STATUS_SHARES = {"withdrawn": 0.599, "active": 0.254, "complete": 0.147}


def pooled_target(withdrawn_median: float = 244.0) -> dict:
    """Derive the pooled calibration target from the published figures.

    Each status is treated as a lognormal pinned by its published mean and
    median, which fixes sigma^2 = 2 ln(mean / median), and the statuses are
    mixed by PJM's queue shares. The mixture mean is exact; the mixture median
    is found by root-finding on the mixture CDF.

    This replaces a target that was originally eyeballed. The eyeballed $110/kW
    turns out to match the news summary's withdrawn median ($103.7/kW derived);
    the technical brief's figure gives $145.2/kW.
    """
    from scipy import optimize, stats

    parts = {
        "withdrawn": (withdrawn_median, PUBLISHED_PJM_BY_STATUS["withdrawn"]["mean"]),
        "active": (85.0, 240.0),
        "complete": (30.0, 84.0),
    }
    comps = {
        k: (np.log(med), np.sqrt(2.0 * np.log(mean / med))) for k, (med, mean) in parts.items()
    }

    def cdf(x: float) -> float:
        return sum(
            PJM_STATUS_SHARES[k] * stats.norm.cdf((np.log(x) - mu) / sig)
            for k, (mu, sig) in comps.items()
        )

    median = float(optimize.brentq(lambda x: cdf(x) - 0.5, 1.0, 1e5))
    mean = float(sum(PJM_STATUS_SHARES[k] * parts[k][1] for k in parts))
    return {"median_usd_per_kw": median, "mean_usd_per_kw": mean,
            "withdrawn_median_used": withdrawn_median}


def fit_to_target(
    df: pd.DataFrame,
    target_median: float,
    target_mean: float,
    base: CostParams = DEFAULT_PARAMS,
    sigmas: tuple[float, ...] = (1.0, 1.1, 1.2, 1.3, 1.4, 1.5, 1.6, 1.7),
) -> tuple[CostParams, dict]:
    """Fit BOTH the tail (locus sigma) and the level (scale) to a target.

    The tail parameter sets the mean-to-median ratio and the scale term sets
    the median, so they are fitted in that order. Needed whenever the target
    itself changes, since a different target implies a different ratio.
    """
    pjm = df[df["region"] == "PJM"]
    want_ratio = target_mean / target_median
    best = None
    for sigma in sigmas:
        trial, _ = fit_scale_for_exponent(
            df, base.exponent, target_median, base.with_(locus_sigma=float(sigma))
        )
        res = run_study(pjm, method="cluster", rule="postage_stamp", params=trial)
        recent = res.assignments[res.assignments["q_year"] >= 2020]["cost_per_kw"]
        ratio = float(recent.mean() / recent.median())
        if best is None or abs(ratio - want_ratio) < best[0]:
            best = (abs(ratio - want_ratio), trial, ratio, float(recent.median()),
                    float(recent.mean()))
    _, params, ratio, med, mean = best
    return params, {
        "target_median": target_median, "target_mean": target_mean,
        "achieved_median": med, "achieved_mean": mean,
        "achieved_ratio": ratio, "target_ratio": want_ratio,
        "locus_sigma": params.locus_sigma, "scale_usd": params.scale_usd,
    }
