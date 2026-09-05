"""Track 6 -- regional variation in the withdrawal-cost cascade.

Question: does the cascade found in track 2 vary meaningfully by balancing
authority, and does that variation track anything structural?

This track exists because of a specific past mistake. carbon-signal-atlas
measured a headline in PJM, generalized it, and then found the generalization
was an artifact of the regions it happened to include. The discipline that
caught it was running the same pipeline over every region available and
reporting the spread before making a universal claim, so that is what happens
here BEFORE track 2's number is written down as a finding.

One asymmetry has to be labelled rather than averaged away: withdrawal dates
are reported region by region. CAISO, ERCOT, ISO-NE, MISO and PJM report them
for over 90% of withdrawals. NYISO and SPP report none, and West and Southeast
report few. Those four regions borrow the pooled timing distribution, so their
cascade numbers carry an assumption the other five do not, and the tables here
flag them instead of mixing them in silently.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

from ..shared.costgen import DEFAULT_PARAMS, CostParams
from . import track2_cascade as t2


def regional_table(
    df: pd.DataFrame,
    cfg: t2.CascadeConfig | None = None,
    params: CostParams = DEFAULT_PARAMS,
) -> pd.DataFrame:
    """Run the cascade over every region and summarize per region."""
    cfg = cfg or t2.CascadeConfig()
    groups = t2.simulate(df, cfg, params)
    return t2.by_region(groups)


def generality(table: pd.DataFrame, treatment: str = "follows_upgrade") -> dict:
    """Does the cascade generalize, and what predicts its size?"""
    col = f"weighted_inflation_{treatment}"
    measured = table[~table["timing_borrowed"]]
    r_p, p_p = stats.pearsonr(table["p_withdraw"], table[col])
    r_s, p_s = stats.spearmanr(table["p_withdraw"], table[col])
    ranked = table.sort_values(col, ascending=False).reset_index(drop=True)
    pjm_rank = int(ranked.index[ranked["region"] == "PJM"][0]) + 1 if "PJM" in set(table["region"]) else -1
    return {
        "treatment": treatment,
        "n_regions": int(len(table)),
        "n_regions_measured_timing": int(len(measured)),
        "min_region": str(ranked.iloc[-1]["region"]),
        "min_inflation": float(ranked.iloc[-1][col]),
        "max_region": str(ranked.iloc[0]["region"]),
        "max_inflation": float(ranked.iloc[0][col]),
        "spread_ratio": float(ranked.iloc[0][col] / ranked.iloc[-1][col]),
        "median_inflation": float(table[col].median()),
        "all_regions_above_one": bool((table[col] > 1.0).all()),
        "all_regions_above_1_5": bool((table[col] > 1.5).all()),
        "pjm_inflation": float(table.loc[table["region"] == "PJM", col].iloc[0]),
        "pjm_rank_of_n": [pjm_rank, int(len(table))],
        "measured_timing_range": [
            float(measured[col].min()),
            float(measured[col].max()),
        ],
        "pearson_r_with_withdrawal_rate": float(r_p),
        "pearson_p": float(p_p),
        "spearman_rho_with_withdrawal_rate": float(r_s),
        "spearman_p": float(p_s),
    }


def structural_predictors(table: pd.DataFrame, treatment: str = "follows_upgrade") -> dict:
    """Which regional characteristic explains the cascade size?

    Candidates: how often projects withdraw, how many projects share a study
    group, and how much capacity survives to be billed. The point is to find
    out whether the cascade needs a regional story at all, or whether it is one
    variable wearing a regional label.
    """
    col = f"weighted_inflation_{treatment}"
    out = {}
    for name in ("p_withdraw", "mean_group_size", "mean_survivor_mw_share"):
        r, p = stats.pearsonr(table[name], table[col])
        out[name] = {"pearson_r": float(r), "p_value": float(p)}
    x = np.column_stack(
        [np.ones(len(table)), table["p_withdraw"], table["mean_group_size"]]
    )
    coef, *_ = np.linalg.lstsq(x, table[col].to_numpy(float), rcond=None)
    pred = x @ coef
    ss_res = float(((table[col] - pred) ** 2).sum())
    ss_tot = float(((table[col] - table[col].mean()) ** 2).sum())
    out["two_variable_fit"] = {
        "intercept": float(coef[0]),
        "coef_p_withdraw": float(coef[1]),
        "coef_mean_group_size": float(coef[2]),
        "r_squared": float(1 - ss_res / ss_tot),
    }
    return out


def run(
    df: pd.DataFrame,
    cfg: t2.CascadeConfig | None = None,
    params: CostParams = DEFAULT_PARAMS,
) -> dict:
    table = regional_table(df, cfg, params)
    return {
        "table": table.to_dict("records"),
        "generality": generality(table),
        "generality_restudy": generality(table, treatment="restudy"),
        "structural_predictors": structural_predictors(table),
        "regions_with_borrowed_timing": table.loc[
            table["timing_borrowed"], "region"
        ].tolist(),
    }
