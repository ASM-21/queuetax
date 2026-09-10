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

#: Same target the original calibration used: pooled median assigned cost per
#: kW for PJM requests entering 2020 or later, built from LBNL's published
#: per-status figures weighted by PJM's observed status shares.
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
