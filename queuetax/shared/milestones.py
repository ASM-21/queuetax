"""Observed queue milestones, measured from real LBNL dates.

Two simulation parameters were originally asserted rather than measured: when
in a project's queue tenure its upgrade cost becomes firm (track 2's scoping
milestone) and how long a study pipeline takes end to end (track 3's study
duration). Both are observable, imperfectly, in the dates LBNL does report, so
they are measured here and the simulations are anchored to the measurements
instead of to a plausible-sounding number.

Coverage is thin and uneven, which is why these are anchors rather than
inputs:

    interconnection agreement dates   6.2% of requests, five regions
    commercial operation dates       55.5% of completed projects

Both subsamples skew toward projects that got far enough to have a milestone
at all, so they describe projects that progressed, not the queue as a whole.
That bias runs in a known direction for track 2: projects that reach an
agreement are slower than average, so the observed request-to-agreement time
is an upper bound on when costs firm up, not a central estimate.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

#: Anything outside this window is a data error rather than a long project.
PLAUSIBLE_DAYS = (0, 10_000)


def _duration(df: pd.DataFrame, end_col: str) -> pd.Series:
    days = (df[end_col] - df["q_date"]).dt.days
    return days[days.between(*PLAUSIBLE_DAYS)]


def request_to_agreement(df: pd.DataFrame) -> dict:
    """Days from interconnection request to interconnection agreement.

    The agreement is the point at which assigned upgrade costs are
    contractually firm. The cost ESTIMATE that drives withdrawal decisions
    arrives earlier, with the system impact study, so this is the late end of
    the window in which track 2's scoping milestone can sit.
    """
    have = df[df["ia_date"].notna()]
    days = _duration(have, "ia_date")
    return {
        "n": int(days.size),
        "coverage": float(df["ia_date"].notna().mean()),
        "regions": sorted(have["region"].unique()),
        "median_days": float(days.median()),
        "p25_days": float(days.quantile(0.25)),
        "p75_days": float(days.quantile(0.75)),
        "by_region_median": {
            str(r): float(v) for r, v in _duration(have, "ia_date").groupby(have["region"]).median().items()
        },
    }


def request_to_operation(df: pd.DataFrame, min_year: int | None = None) -> dict:
    """Days from interconnection request to commercial operation, for completers.

    This is the quantity track 3 simulates. Restricting to a cohort matters:
    the pipeline got slower over time, and comparing a simulation of the 2015+
    cohort against a median that includes 2003 projects would calibrate to the
    wrong decade.
    """
    have = df[(df["outcome"] == "completed") & df["on_date"].notna()]
    if min_year is not None:
        have = have[have["q_year"] >= min_year]
    days = _duration(have, "on_date")
    return {
        "n": int(days.size),
        "coverage_among_completed": float(
            df.loc[df["outcome"] == "completed", "on_date"].notna().mean()
        ),
        "min_year": min_year,
        "median_days": float(days.median()),
        "p25_days": float(days.quantile(0.25)),
        "p75_days": float(days.quantile(0.75)),
    }


def signed_share_after_agreement_milestone(
    df: pd.DataFrame, agreement_day: float | None = None
) -> dict:
    """Of projects that withdrew after the agreement milestone, how many had signed?

    Queue tenure past the median request-to-agreement time is not evidence that
    a project signed an interconnection agreement: many projects linger without
    one. Track 10 originally treated every such withdrawal as a post-agreement
    termination owing the top penalty tier. This measures how often that was
    true, using only regions that report agreement dates at all, so that a
    missing date means an unsigned project rather than an unreported one.

    The result is a lower bound, since some signed projects in reporting regions
    will still lack a date. The best-reporting region is returned alongside as a
    plausible upper value.
    """
    if agreement_day is None:
        agreement_day = request_to_agreement(df)["median_days"]
    reporting = sorted(df.loc[df["ia_date"].notna(), "region"].unique())
    w = df[
        (df["outcome"] == "withdrawn")
        & df["tenure_observed"]
        & df["region"].isin(reporting)
        & (df["tenure_days"] > agreement_day)
    ]
    by_region = w.groupby("region")["ia_date"].apply(lambda s: float(s.notna().mean()))
    counts = w["region"].value_counts()
    well_reported = by_region[counts.reindex(by_region.index).fillna(0) >= 50]
    return {
        "share": float(w["ia_date"].notna().mean()) if len(w) else float("nan"),
        "n": int(len(w)),
        "agreement_day": float(agreement_day),
        "reporting_regions": reporting,
        "by_region": {str(k): float(v) for k, v in by_region.items()},
        "upper_share": float(well_reported.max()) if len(well_reported) else float("nan"),
        "upper_region": str(well_reported.idxmax()) if len(well_reported) else None,
    }


def summary(df: pd.DataFrame, evaluation_from: int = 2015) -> dict:
    """Everything the simulations anchor to, in one payload."""
    ia = request_to_agreement(df)
    cod_all = request_to_operation(df)
    cod_cohort = request_to_operation(df, min_year=evaluation_from)
    return {
        "request_to_agreement": ia,
        "request_to_operation_all": cod_all,
        "request_to_operation_cohort": cod_cohort,
        "scoping_window_days": [365.0, ia["median_days"]],
        "note": (
            "Track 2's scoping milestone must sit inside scoping_window_days: "
            "not before a study cycle could plausibly produce a cost estimate, "
            "and not after the median project has already signed an agreement."
        ),
    }
