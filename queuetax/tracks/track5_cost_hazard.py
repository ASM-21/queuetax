"""Track 5 -- queue cost as a predictor of withdrawal.

Question as originally posed: is assigned network upgrade cost a leading
indicator of withdrawal, so that the cost estimate arriving mid-study actually
CAUSES the withdrawal that track 2 treats as exogenous?

That question cannot be answered here, and saying so precisely is the useful
part. QueueTax generates costs from a model that never looks at outcomes (see
costgen). Testing whether those costs predict withdrawal would test the
simulator, not the world. Any repo that generates cost from status and then
"finds" that cost predicts status has measured its own assumption.

So this track does three things instead, in increasing order of usefulness:

1. A REAL survival model. Cox proportional hazards on observed queue tenure,
   with real covariates only (capacity, technology, region, cohort). No
   modeled dollars anywhere. These hazard ratios are measurements.

2. A NEGATIVE CONTROL. Add the modeled cost as a covariate and confirm its
   hazard ratio sits at 1. If it does not, the cost model is leaking outcome
   information and every other track is contaminated.

   A reader who wants the causal estimate should not use this track. "An
   Empirical Analysis of the Interconnection Queue" (NBER Working Paper 31946,
   2023) estimates it directly from project-level cost data, finds that high
   interconnection costs are a key driver of withdrawal, and evaluates reforms
   in a dynamic structural model. What follows is the second-best version
   available without that data.

3. A CALIBRATION INVERSION. LBNL reports that withdrawn PJM projects carried
   roughly eight times the network upgrade cost of completed ones ($563/kW
   against $71/kW). Given the real queue, how strong would the cost-withdrawal
   coupling have to be to produce a gap that size, and how much of the gap
   appears with no coupling at all, purely because congested loci and long
   tenures produce both high costs and high withdrawal? The answer is an
   IMPLIED coupling, not a measured one, and check_claims flags it as such.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import optimize

from ..shared import hazard
from ..shared.cost_model import run_study
from ..shared.costgen import DEFAULT_PARAMS, CostParams

#: LBNL PJM 2020-2022: network upgrade cost, withdrawn versus complete.
LBNL_WITHDRAWN_OVER_COMPLETE = 563.0 / 71.0


def timing_regions(df: pd.DataFrame) -> list[str]:
    """Regions whose withdrawal dates are actually reported."""
    _, borrowed = hazard.region_tenure_samplers(df)
    return sorted(set(df["region"].unique()) - borrowed)


def survival_frame(df: pd.DataFrame, params: CostParams = DEFAULT_PARAMS) -> pd.DataFrame:
    """Tenure, event flag, real covariates, and the modeled cost covariate."""
    keep = df[df["region"].isin(timing_regions(df))].copy()
    res = run_study(keep, method="cluster", rule="postage_stamp", params=params)
    cost = res.assignments[["project_id", "network_per_kw"]]
    out = keep.merge(cost, on="project_id", validate="one_to_one")
    out = out[out["tenure_days"] > 0].copy()
    out["event"] = ((out["outcome"] == "withdrawn") & out["tenure_observed"]).astype(int)
    out["log_mw"] = np.log(out["mw"].clip(lower=0.1))
    out["cohort"] = out["q_year"] - 2000
    out["log2_cost_per_kw"] = np.log2(out["network_per_kw"].clip(lower=1.0))
    return out


def cox_model(frame: pd.DataFrame, with_cost: bool = False) -> dict:
    """Cox proportional hazards on queue tenure.

    Completion and still-active status are censoring events, so the estimated
    hazard is cause-specific for withdrawal, which is the object the cascade
    simulation consumes. Withdrawals without a reported date are censored too:
    the fact is known, the timing is not, and pretending otherwise would put
    every undated withdrawal at the end of the study window.
    """
    from lifelines import CoxPHFitter

    cols = ["tenure_days", "event", "log_mw", "cohort", "technology", "region"]
    if with_cost:
        cols.append("log2_cost_per_kw")
    d = pd.get_dummies(
        frame[cols], columns=["technology", "region"], drop_first=True, dtype=float
    )
    cph = CoxPHFitter(penalizer=0.01)
    cph.fit(d, duration_col="tenure_days", event_col="event")
    summary = cph.summary
    out = {
        "n": int(len(d)),
        "n_events": int(frame["event"].sum()),
        "concordance": float(cph.concordance_index_),
        "hazard_ratios": {k: float(v) for k, v in summary["exp(coef)"].items()},
        "p_values": {k: float(v) for k, v in summary["p"].items()},
    }
    if with_cost:
        out["cost_hazard_ratio_per_doubling"] = float(summary.loc["log2_cost_per_kw", "exp(coef)"])
        out["cost_hr_ci"] = [
            float(summary.loc["log2_cost_per_kw", "exp(coef) lower 95%"]),
            float(summary.loc["log2_cost_per_kw", "exp(coef) upper 95%"]),
        ]
        out["cost_p_value"] = float(summary.loc["log2_cost_per_kw", "p"])
    return out


def negative_control(frame: pd.DataFrame, tolerance: float = 0.05) -> dict:
    """Does the modeled cost leak outcome information into the tracks?

    Passing means the hazard ratio for modeled cost is close to 1 and its
    confidence interval covers 1: the simulator knows nothing about who
    withdrew. Failing would invalidate tracks 1, 2, 4 and 6, not just this one.
    """
    fit = cox_model(frame, with_cost=True)
    hr = fit["cost_hazard_ratio_per_doubling"]
    lo, hi = fit["cost_hr_ci"]
    return {
        "cost_hazard_ratio_per_doubling": hr,
        "ci": [lo, hi],
        "p_value": fit["cost_p_value"],
        "ci_covers_one": bool(lo <= 1.0 <= hi),
        "within_tolerance": bool(abs(hr - 1.0) <= tolerance),
        "passes": bool(abs(hr - 1.0) <= tolerance),
        "tolerance": tolerance,
        "concordance": fit["concordance"],
    }


def _selected_ratio(cost_per_kw: np.ndarray, beta: float, base_rate: float, seed: int) -> float:
    """Mean cost among withdrawn over mean cost among completed, given coupling.

    A logistic selection model in log2 cost, with the intercept solved so the
    overall withdrawal rate stays at the real one. beta is the log-odds change
    per doubling of assigned cost.
    """
    x = np.log2(np.clip(cost_per_kw, 1.0, None))
    x = x - x.mean()

    def mean_p(alpha: float) -> float:
        return float((1.0 / (1.0 + np.exp(-(alpha + beta * x)))).mean())

    alpha = optimize.brentq(lambda a: mean_p(a) - base_rate, -30, 30)
    p = 1.0 / (1.0 + np.exp(-(alpha + beta * x)))
    rng = np.random.default_rng(seed)
    withdrew = rng.random(p.size) < p
    if withdrew.all() or (~withdrew).all():
        return np.nan
    return float(cost_per_kw[withdrew].mean() / cost_per_kw[~withdrew].mean())


def implied_coupling(
    frame: pd.DataFrame,
    target_ratio: float = LBNL_WITHDRAWN_OVER_COMPLETE,
    seed: int = 20260904,
) -> dict:
    """How strong must cost-driven withdrawal be to explain LBNL's observed gap?

    Reported as an odds ratio per doubling of assigned cost. This is an IMPLIED
    quantity: it is what the coupling would have to be if assigned cost were
    the only thing driving the difference between withdrawn and completed
    project costs, under this repo's cost model. It is not a measurement, and
    it is an upper bound on the true coupling to the extent that other
    mechanisms (developer quality, financing, offtake) also separate the two
    groups.
    """
    cost = frame["network_per_kw"].to_numpy(float)
    base_rate = float((frame["outcome"] == "withdrawn").mean())

    zero_coupling = _selected_ratio(cost, 0.0, base_rate, seed)

    def gap(beta: float) -> float:
        return _selected_ratio(cost, beta, base_rate, seed) - target_ratio

    try:
        beta = optimize.brentq(gap, 0.0, 8.0, xtol=1e-3)
        achieved = _selected_ratio(cost, beta, base_rate, seed)
        solved = True
    except ValueError:
        beta, achieved, solved = np.nan, _selected_ratio(cost, 8.0, base_rate, seed), False

    return {
        "target_ratio_withdrawn_over_complete": target_ratio,
        "ratio_with_zero_coupling": zero_coupling,
        "share_of_gap_from_exposure_alone": float((zero_coupling - 1) / (target_ratio - 1)),
        "implied_beta_log_odds_per_doubling": float(beta),
        "implied_odds_ratio_per_doubling": float(np.exp(beta)) if solved else np.nan,
        "achieved_ratio": achieved,
        "solved": solved,
        "base_withdrawal_rate": base_rate,
        "is_simulated_branch": True,
    }


def run(df: pd.DataFrame, params: CostParams = DEFAULT_PARAMS) -> dict:
    frame = survival_frame(df, params=params)
    real = cox_model(frame, with_cost=False)
    return {
        "regions_with_reported_timing": timing_regions(df),
        "cox_real_covariates": real,
        "negative_control": negative_control(frame),
        "implied_coupling": implied_coupling(frame),
        "cost_input_is_simulated": True,
    }
