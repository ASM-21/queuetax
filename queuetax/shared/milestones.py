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



#: A region's agreement dates are treated as informative only above this
#: recording rate. Below it, a missing date says more about the data than
#: about whether a project signed.
MIN_AGREEMENT_DATE_COVERAGE = 0.50


def agreement_date_coverage(df: pd.DataFrame) -> dict:
    """How often a signed agreement is actually recorded, by region.

    Every operational project signed an interconnection agreement, so the share
    of operational projects carrying an agreement date measures the recording
    rate directly. An earlier version of this repository treated any region
    that reported some agreement dates as informative, which let regions
    recording 35% (West) and 3.5% (Southeast) of agreements count their missing
    dates as unsigned projects.
    """
    op = df[df["outcome"] == "completed"]
    return {
        str(r): float(g["ia_date"].notna().mean())
        for r, g in op.groupby("region")
    }


def post_agreement_withdrawal_share(df: pd.DataFrame) -> dict:
    """Share of agreement-signers that later withdrew, cohorts 2000-2022."""
    signed = df[df["ia_date"].notna() & df["ia_date"].dt.year.between(2000, 2022)]
    wd = signed["outcome"] == "withdrawn"
    return {
        "n": int(len(signed)),
        "by_count": float(wd.mean()) if len(signed) else float("nan"),
        "by_capacity": float(signed.loc[wd, "mw"].sum() / signed["mw"].sum())
        if len(signed) else float("nan"),
    }


def signed_share_after_agreement_milestone(
    df: pd.DataFrame,
    agreement_day: float | None = None,
    min_coverage: float = MIN_AGREEMENT_DATE_COVERAGE,
) -> dict:
    """Of projects that withdrew after the agreement milestone, how many had signed?

    Tenure past the median request-to-agreement time is not evidence of a
    signed agreement, and the top penalty tier requires one. This estimate has
    been revised twice, and all three versions are returned so the revision is
    visible:

        raw        missing dates counted as unsigned, across every region that
                   records any dates. Biased low: it included regions that
                   record a third or less of the agreements they had.
        share      coverage-corrected. Restricted to regions recording at least
                   half of signed agreements, with each region's observed share
                   divided by its recording rate. The default.
        implied    an external-anchor upper estimate. This release shows far
                   fewer agreement-signers withdrawing than Berkeley Lab's 2026
                   edition does (41% of capacity). If that gap is withdrawn
                   signers losing their agreement dates more often than other
                   signers, the relative recording rate follows from the two
                   figures, and so does a correction. Assumption-laden: the
                   2026 figure also includes a 2025 withdrawal wave this
                   release does not, so this is a bound, not an estimate.
    """
    if agreement_day is None:
        agreement_day = request_to_agreement(df)["median_days"]
    coverage = agreement_date_coverage(df)
    late = df[
        (df["outcome"] == "withdrawn")
        & df["tenure_observed"]
        & (df["tenure_days"] > agreement_day)
    ]
    reporting = sorted(r for r, c in coverage.items() if c > 0)
    raw_pool = late[late["region"].isin(reporting)]

    by_region = {}
    weighted, weights = 0.0, 0
    for region, g in late.groupby("region"):
        c = coverage.get(str(region), 0.0)
        observed = float(g["ia_date"].notna().mean())
        corrected = min(observed / c, 1.0) if c > 0 else float("nan")
        informative = c >= min_coverage
        by_region[str(region)] = {
            "n": int(len(g)), "observed": observed, "coverage": c,
            "corrected": corrected, "informative": bool(informative),
        }
        if informative:
            weighted += corrected * len(g)
            weights += len(g)
    share = weighted / weights if weights else float("nan")

    informative = {r: v for r, v in by_region.items() if v["informative"]}
    upper_region = max(informative, key=lambda r: informative[r]["corrected"]) if informative else None

    from . import evidence

    # Berkeley Lab, Queued Up 2026 Edition: 41% of CAPACITY that signed
    # agreements 2000-2022 had withdrawn by the end of 2025. Read from the
    # evidence ledger so the figure has one definition.
    anchor = post_agreement_withdrawal_share(df)
    obs = anchor["by_capacity"]
    lbnl = evidence.value("lbnl_2026_post_ia_withdrawn_capacity")
    relative_recording = (obs / (1 - obs)) / (lbnl / (1 - lbnl))
    implied = min(share / relative_recording, 1.0)

    return {
        "share": float(share),
        "raw_share": float(raw_pool["ia_date"].notna().mean()) if len(raw_pool) else float("nan"),
        "implied_share": float(implied),
        "n": int(weights),
        "agreement_day": float(agreement_day),
        "informative_regions": sorted(informative),
        "coverage": coverage,
        "by_region": by_region,
        "upper_share": float(informative[upper_region]["corrected"]) if upper_region else float("nan"),
        "upper_region": upper_region,
        "external_anchor": {
            "this_release_post_agreement_withdrawal_by_capacity": obs,
            "lbnl_2026_post_agreement_withdrawal_by_capacity": lbnl,
            "implied_relative_recording_rate_for_withdrawn_signers": float(relative_recording),
        },
    }


#: Recording rates at which a region's agreement dates are trusted. 0.84 is
#: the lowest rate Berkeley Lab's 2026 edition reports among the regions it
#: calls well recorded (CAISO); this release's own rates are lower for CAISO,
#: so the thresholds are read against this file, not that one.
COVERAGE_THRESHOLDS = (0.30, 0.50, 0.70, 0.84, 0.95)


def signed_share_by_threshold(
    df: pd.DataFrame, thresholds: tuple[float, ...] = COVERAGE_THRESHOLDS
) -> list[dict]:
    """How the signed share moves with the recording rate a region must clear.

    The default trusts regions recording at least half of signed agreements.
    A stricter bar drops regions and moves the estimate; a looser one admits
    regions whose missing dates are mostly recording gaps. The sweep shows
    which conclusion depends on where the bar sits.
    """
    rows = []
    for threshold in thresholds:
        est = signed_share_after_agreement_milestone(df, min_coverage=threshold)
        rows.append({
            "min_coverage": float(threshold),
            "signed_share": est["share"],
            "regions": est["informative_regions"],
            "n": est["n"],
        })
    return rows


def agreement_timing_by_cohort(df: pd.DataFrame) -> list[dict]:
    """Request-to-agreement medians by request cohort.

    The pooled 792-day median is dominated by older cohorts. Berkeley Lab
    reports the median exceeded three years in 2025. The latest cohort here is
    right-censored: its projects that already have agreements are the fast
    ones, so its median understates.
    """
    ia = df[df["ia_date"].notna()].copy()
    ia["days"] = (ia["ia_date"] - ia["q_date"]).dt.days
    ia = ia[ia["days"].between(*PLAUSIBLE_DAYS)]
    rows = []
    for lo, hi in ((2000, 2009), (2010, 2014), (2015, 2017), (2018, 2020), (2021, 2024)):
        s = ia[ia["q_year"].between(lo, hi)]["days"]
        rows.append({"cohort": f"{lo}-{hi}", "median_days": float(s.median()),
                     "n": int(len(s)), "right_censored": hi >= 2021})
    return rows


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
