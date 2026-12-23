"""Withdrawal bursts: how synchronized withdrawals are in calendar time.

The cascade (track 2) draws each withdrawing project's time to withdrawal
independently from the observed distribution. Real withdrawals arrive in
bursts: monthly counts are far more dispersed than independent timing
produces (external_validation.withdrawal_clustering here, and Heidari 2026
across seven ISOs). A burst is what a cluster decision point produces, because
every member of a queue operator's study cohort faces the same deadline.

This module adds one parameter per region, the burst share omega. Each
withdrawing project withdraws at its cohort's shared calendar date with
probability omega, and at its own independently drawn tenure otherwise. A
cohort is one queue operator's requests in one 12-month window, the same
window the study groups use. The shared date is the cohort's mean request date
plus one draw from the region's observed tenure distribution, plus up to
JITTER_DAYS either side, so the marginal timing is almost unchanged and only
the co-occurrence moves.

omega is calibrated region by region: applied to the real request dates of
dated withdrawals, the process must reproduce the dispersion index of their
real withdrawal dates. That is a calibration, not a validation. Matching the
dispersion is the construction; what the experiment in track 2 tests is what
that much synchronization does to the cascade. Decision points are one
mechanism consistent with the dispersion, not the only one, and the module
claims no more than that.
"""

from __future__ import annotations

import hashlib

import numpy as np
import pandas as pd

from . import hazard
from .cost_model import Q_DAY_ORIGIN
from .schema import as_text

WINDOW_MARK = " | W"
#: Decision deadlines spread withdrawals over a few weeks, not one day.
JITTER_DAYS = 15.0
#: Burst shares tried during calibration.
OMEGA_GRID = tuple(float(x) for x in np.round(np.linspace(0.0, 1.0, 21), 2))
#: A region needs this many distinct withdrawal months to measure dispersion.
MIN_MONTHS = 24
CALIBRATION_REPS = 8


def dispersion_index(dates: pd.Series) -> float:
    """Variance over mean of monthly event counts. Independent arrivals give 1."""
    months = dates.dt.to_period("M")
    counts = months.value_counts()
    full = counts.reindex(
        pd.period_range(counts.index.min(), counts.index.max(), freq="M"), fill_value=0
    )
    return float(full.var() / full.mean()) if full.mean() > 0 else float("nan")


def cohort_of(df: pd.DataFrame) -> pd.Series:
    """Queue operator by cluster window, read off the study-group key."""
    window = as_text(df["cluster_key"]).str.rsplit(WINDOW_MARK, n=1).str[1]
    return as_text(df["entity"]) + "|W" + window


def cohort_of_group(group) -> str:
    operator = group.locus.split(" | ")[0]
    return f"{operator}|W{group.key.rsplit(WINDOW_MARK, 1)[1]}"


def cohort_anchor_days(df: pd.DataFrame) -> dict[str, float]:
    """Each cohort's mean request date, in days since Q_DAY_ORIGIN."""
    days = (df["q_date"] - Q_DAY_ORIGIN).dt.days.astype(float)
    return days.groupby(cohort_of(df)).mean().to_dict()


def _keyed_rng(seed: int, key: str) -> np.random.Generator:
    digest = hashlib.blake2b(f"{seed}::burst::{key}".encode(), digest_size=8).digest()
    return np.random.default_rng(int.from_bytes(digest, "big"))


def cohort_dates(
    anchor_day: float, sampler: hazard.TenureSampler, n: int, seed: int, cohort: str
) -> np.ndarray:
    """One shared calendar date per Monte Carlo draw, the same for every group
    in the cohort, so a burst reaches across the cohort's study groups."""
    return anchor_day + sampler.sample(n, _keyed_rng(seed, cohort))


def synchronize(
    tenure: np.ndarray,
    q_days: np.ndarray,
    shared_dates: np.ndarray,
    omega: float,
    rng: np.random.Generator,
    jitter: float = JITTER_DAYS,
) -> np.ndarray:
    """Move a share omega of members onto the cohort's shared date.

    `tenure` is (draws, members) of independent draws. A synchronized member's
    tenure is the shared date minus its own request date, so members who
    applied later in the window reach the same deadline sooner after applying.
    A shared date before a member's request is clipped to one day, which is
    pre-scope either way, so the clip cannot create stranding.
    """
    sync = rng.random(tenure.shape) < omega
    offset = rng.uniform(-jitter, jitter, tenure.shape)
    synced = shared_dates[:, None] - q_days[None, :] + offset
    return np.where(sync, np.maximum(synced, 1.0), tenure)


def dated_withdrawals(df: pd.DataFrame) -> pd.DataFrame:
    """Withdrawn requests that report a withdrawal date: the set both the real
    and the simulated dispersion are computed on, so they count the same
    events."""
    return df[(df["outcome"] == "withdrawn") & df["wd_date"].notna()]


def simulated_dispersion(
    withdrawals: pd.DataFrame,
    anchors: dict[str, float],
    sampler: hazard.TenureSampler,
    omega: float,
    rng: np.random.Generator,
    jitter: float = JITTER_DAYS,
) -> float:
    """Dispersion of simulated withdrawal dates for these real requests.

    Draw order is fixed whatever omega is, so a calibration that reuses a seed
    across omegas compares the same draws, synchronized more or less.
    """
    n = len(withdrawals)
    own = sampler.sample(n, rng)
    cohorts = cohort_of(withdrawals)
    names = cohorts.unique()
    shared_tenure = dict(zip(names, sampler.sample(len(names), rng)))
    u = rng.random(n)
    offset = rng.uniform(-jitter, jitter, n)
    q = (withdrawals["q_date"] - Q_DAY_ORIGIN).dt.days.to_numpy(dtype=float)
    shared = cohorts.map(anchors).to_numpy(dtype=float) + cohorts.map(shared_tenure).to_numpy(
        dtype=float
    )
    tenure = np.where(u < omega, np.maximum(shared - q + offset, 1.0), own)
    dates = withdrawals["q_date"] + pd.to_timedelta(tenure, unit="D")
    return dispersion_index(dates)


def _first_crossing(grid: tuple[float, ...], curve: list[float], target: float) -> float:
    if curve[0] >= target:
        return 0.0
    for i in range(1, len(grid)):
        if curve[i] >= target:
            lo, hi = curve[i - 1], curve[i]
            frac = (target - lo) / (hi - lo) if hi > lo else 1.0
            return float(grid[i - 1] + frac * (grid[i] - grid[i - 1]))
    return 1.0


def calibrate(
    df: pd.DataFrame,
    seed: int = 20260904,
    reps: int = CALIBRATION_REPS,
    grid: tuple[float, ...] = OMEGA_GRID,
) -> dict:
    """The burst share that reproduces each region's observed dispersion."""
    samplers, borrowed = hazard.region_tenure_samplers(df)
    anchors = cohort_anchor_days(df)
    rows = []
    for region, w in dated_withdrawals(df).groupby("region"):
        if w["wd_date"].dt.to_period("M").nunique() < MIN_MONTHS:
            continue
        real = dispersion_index(w["wd_date"])
        curve = [
            float(np.mean([
                simulated_dispersion(w, anchors, samplers[region], omega,
                                     np.random.default_rng([seed, rep]))
                for rep in range(reps)
            ]))
            for omega in grid
        ]
        rows.append({
            "region": str(region),
            "n_dated_withdrawals": int(len(w)),
            "real": float(real),
            "independent": curve[0],
            "fully_synchronized": curve[-1],
            "omega": _first_crossing(grid, curve, real),
            "reachable": bool(curve[-1] >= real),
            "timing_borrowed": bool(region in borrowed),
            # Only regions whose withdrawal timing is measured are fitted, by
            # the same rule that gives a region its own tenure sampler. Where
            # under half of withdrawals carry a date, the dated ones say more
            # about how dates were recorded than about when projects left:
            # West (7.5% dated) cannot be matched at any burst share.
            "calibrated": bool(region not in borrowed),
            "curve": curve,
        })
    omegas = [r["omega"] for r in rows if r["calibrated"]]
    return {
        "by_region": rows,
        "pooled_omega": float(np.median(omegas)) if omegas else 0.0,
        "grid": list(grid),
        "jitter_days": JITTER_DAYS,
        "reps": reps,
        "note": (
            "omega is fitted to one statistic per region: the monthly "
            "dispersion of dated withdrawals. Regions whose withdrawal timing "
            "is borrowed, or unreported, take the median of the fitted regions."
        ),
    }
