"""Empirical withdrawal behaviour, estimated from the real LBNL queue.

Track 2's Monte Carlo needs two things the queue data can supply directly:

    how often  -- the probability a request eventually withdraws, taken from
                  STATUS on mature cohorts, which is complete information
    when       -- the distribution of time from request to withdrawal, which
                  is only observed for the roughly half of withdrawn projects
                  that report a withdrawal date

The split matters. Withdrawal probability is measured; withdrawal timing is
measured on a subsample that may not represent the rest, so
`dated_subsample_bias` quantifies that gap and track 8 re-runs the headline
with a deliberately shifted timing distribution.

The hazard is a cause-specific hazard for withdrawal: completions are treated
as censoring events. That is the right object for "given a project is still in
the queue at day t, what is its instantaneous risk of withdrawing", which is
what the cascade simulation consumes.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

MATURE_THROUGH = 2018


def withdrawal_probability(
    df: pd.DataFrame, by: list[str] | None = None, mature_through: int = MATURE_THROUGH
) -> pd.Series | float:
    """Share of mature-cohort requests that ended in withdrawal.

    Restricted to cohorts old enough to have resolved. Including recent
    cohorts, where most projects are still active, understates withdrawal
    because "not yet withdrawn" gets counted as "did not withdraw".
    """
    mature = df[df["q_year"] <= mature_through]
    resolved = mature[mature["outcome"].isin(["withdrawn", "completed"])]
    if by is None:
        return float((resolved["outcome"] == "withdrawn").mean())
    return resolved.groupby(by)["outcome"].apply(lambda s: float((s == "withdrawn").mean()))


def withdrawal_tenure_days(df: pd.DataFrame) -> np.ndarray:
    """Observed days from request to withdrawal (dated subsample only)."""
    w = df[(df["outcome"] == "withdrawn") & df["tenure_observed"]]
    return w["tenure_days"].to_numpy(dtype=float)


def dated_subsample_bias(df: pd.DataFrame) -> dict:
    """How different are withdrawn projects that report a date from those that do not?

    Compares capacity, request year and regional mix. A large gap would mean
    the timing model is fitted on an unrepresentative slice.
    """
    w = df[df["outcome"] == "withdrawn"]
    dated, undated = w[w["tenure_observed"]], w[~w["tenure_observed"]]
    regions = sorted(set(w["region"]))
    p_dated = dated["region"].value_counts(normalize=True).reindex(regions).fillna(0)
    p_undated = undated["region"].value_counts(normalize=True).reindex(regions).fillna(0)
    return {
        "dated_share": float(w["tenure_observed"].mean()),
        "n_dated": int(len(dated)),
        "n_undated": int(len(undated)),
        "median_mw_dated": float(dated["mw"].median()),
        "median_mw_undated": float(undated["mw"].median()),
        "median_q_year_dated": float(dated["q_year"].median()),
        "median_q_year_undated": float(undated["q_year"].median()),
        # Total variation distance between the two regional mixes, 0 = identical.
        "region_mix_tvd": float(0.5 * np.abs(p_dated - p_undated).sum()),
    }


def kaplan_meier_withdrawal(df: pd.DataFrame) -> pd.DataFrame:
    """Cause-specific withdrawal survival curve over queue tenure.

    Event  = withdrawal with an observed date.
    Censor = completion, still active, or withdrawal with no reported date
             (the fact of withdrawal is known, the timing is not).
    """
    from lifelines import KaplanMeierFitter

    d = df[df["tenure_days"].notna()].copy()
    event = (d["outcome"] == "withdrawn") & d["tenure_observed"]
    kmf = KaplanMeierFitter()
    kmf.fit(d["tenure_days"].to_numpy(float), event.to_numpy(bool), label="in_queue")
    out = kmf.survival_function_.reset_index()
    out.columns = ["tenure_days", "survival"]
    out["cumulative_withdrawal_hazard"] = -np.log(out["survival"].clip(lower=1e-12))
    return out


class TenureSampler:
    """Draw times-to-withdrawal from the observed distribution.

    Sampling from the empirical distribution rather than from a fitted mean
    keeps the shape of the real hazard, which is strongly non-constant: the
    risk of withdrawal peaks a year or two into the queue rather than being
    spread evenly over tenure. A constant-rate approximation understates how
    much withdrawal happens after upgrades are scoped, which is exactly the
    quantity track 2 measures.
    """

    def __init__(self, tenure_days: np.ndarray, shift: float = 1.0):
        self.values = np.asarray(tenure_days, dtype=float)
        if self.values.size == 0:
            raise ValueError("no observed withdrawal tenures to sample from")
        self.shift = float(shift)

    def sample(self, n: int, rng: np.random.Generator) -> np.ndarray:
        return rng.choice(self.values, size=n, replace=True) * self.shift

    @property
    def median(self) -> float:
        return float(np.median(self.values) * self.shift)


#: Regions where withdrawal timing is essentially unreported. Their samplers
#: borrow the pooled distribution, and every result that depends on timing in
#: those regions is flagged rather than presented alongside measured regions.
MIN_TIMING_COVERAGE = 0.50


def region_tenure_samplers(
    df: pd.DataFrame, min_coverage: float = MIN_TIMING_COVERAGE, shift: float = 1.0
) -> tuple[dict[str, TenureSampler], set[str]]:
    """Per-region withdrawal-timing samplers, plus the set that had to borrow.

    Withdrawal-date reporting is not missing at random: it is missing by
    region. CAISO, ERCOT, ISO-NE, MISO and PJM report dates for over 90% of
    withdrawals; NYISO and SPP report none at all, and West and Southeast
    report few. Pooling all regions into one timing distribution would quietly
    apply PJM's queue dynamics to NYISO. Regions below `min_coverage` borrow
    the pooled distribution and are named in the returned set so track 6 can
    label them.
    """
    pooled = TenureSampler(withdrawal_tenure_days(df), shift=shift)
    samplers: dict[str, TenureSampler] = {}
    borrowed: set[str] = set()
    for region, block in df.groupby("region"):
        w = block[block["outcome"] == "withdrawn"]
        coverage = float(w["tenure_observed"].mean()) if len(w) else 0.0
        values = w.loc[w["tenure_observed"], "tenure_days"].to_numpy(float)
        if coverage >= min_coverage and values.size >= 100:
            samplers[str(region)] = TenureSampler(values, shift=shift)
        else:
            samplers[str(region)] = pooled
            borrowed.add(str(region))
    return samplers, borrowed


def scope_day_quantile(sampler: TenureSampler, scope_day: float) -> float:
    """Share of withdrawals that happen AFTER an upgrade is scoped on `scope_day`.

    This single number drives the size of the cascade: withdrawals before
    scoping never enter a study group, so they cost nobody anything.
    """
    return float((sampler.values * sampler.shift > scope_day).mean())
