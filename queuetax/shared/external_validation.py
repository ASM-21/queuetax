"""Checks against published real-world outcomes, 2024-2026.

validation.py scores the cost model against aggregates it was never fitted to.
This module does the same for the MECHANISMS: the cascade, penalty collection,
and withdrawal timing, against what actually happened in cluster studies after
Order No. 2023. Every target comes from the evidence ledger with its source,
and secondary sources are labelled as such.

Each check returns pass, fail, or not testable, with the reason. A model that
passes everything here has not been validated; one that fails something has
learned where it is wrong. Both are reported.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from . import evidence, hazard


def dispersion_index(dates: pd.Series) -> float:
    """Variance over mean of monthly event counts. Independent arrivals give 1."""
    months = dates.dt.to_period("M")
    counts = months.value_counts()
    full = counts.reindex(
        pd.period_range(counts.index.min(), counts.index.max(), freq="M"), fill_value=0
    )
    return float(full.var() / full.mean()) if full.mean() > 0 else float("nan")


def withdrawal_clustering(df: pd.DataFrame, seed: int = 20260904) -> dict:
    """Are real withdrawals clustered in time, and does the model reproduce it?

    The model draws each project's time-to-withdrawal independently from the
    observed distribution. Applying exactly that process to the real request
    dates gives the dispersion the model implies. Comparing it with the real
    withdrawal dates tests the independence assumption directly, and the
    expectation, per Heidari (2026), is that the model fails.
    """
    rng = np.random.default_rng(seed)
    samplers, _ = hazard.region_tenure_samplers(df)
    rows = []
    for region, g in df[df["outcome"] == "withdrawn"].groupby("region"):
        real = g["wd_date"].dropna()
        if real.dt.to_period("M").nunique() < 24:
            continue
        tenure = samplers[region].sample(len(g), rng)
        simulated = g["q_date"] + pd.to_timedelta(tenure, unit="D")
        rows.append({
            "region": str(region),
            "real": dispersion_index(real),
            "model": dispersion_index(simulated),
        })
    table = pd.DataFrame(rows)
    return {
        "by_region": table.to_dict("records"),
        "real_range": [float(table["real"].min()), float(table["real"].max())],
        "model_range": [float(table["model"].min()), float(table["model"].max())],
        "published_range": [evidence.value("heidari_dispersion_min"),
                            evidence.value("heidari_dispersion_max")],
        "model_understates_clustering": bool((table["model"] < table["real"]).mean() > 0.5),
        "source": evidence.cite("heidari_dispersion_max"),
    }


def scorecard(df: pd.DataFrame, track2: dict, track10: dict) -> dict:
    """Every mechanism check, from the published results of tracks 2 and 10."""
    from . import milestones

    checks = {}

    spp = (evidence.value("spp_disis2024_withdrawn_allocated")
           / evidence.value("spp_disis2024_allocated"))
    model = track2["headline"]["stranded_share_of_initial"]
    checks["stranded_share"] = {
        "published": spp, "model": model, "tolerance": 0.05,
        "verdict": "pass" if abs(model - spp) <= 0.05 else "fail",
        "source": evidence.cite("spp_disis2024_withdrawn_allocated"),
        "note": "SPP DISIS-2024-001 after Phase 1; a single cluster, secondary source.",
    }

    jumps = [1 + evidence.value("pjm_tc1_increase_bethel"),
             1 + evidence.value("pjm_tc1_increase_gaston")]
    lo = track2["headline"]["weighted_inflation_restudy"]
    hi = track2["headline"]["weighted_inflation_follows_upgrade"]
    checks["post_decision_cost_jumps"] = {
        "published": jumps, "model_band": [lo, hi],
        "verdict": "pass" if all(lo <= j <= hi for j in jumps) else "fail",
        "source": evidence.cite("pjm_tc1_increase_gaston"),
        "note": ("Two projects, and PJM says the increases also reflect updated "
                 "equipment costs, so a pass here does not isolate the cascade."),
    }

    checks["penalties_short_of_shift"] = {
        "published_underfunded_usd": evidence.value("pjm_tc1_underfunded"),
        "model_coverage": track10["headline"]["coverage_ratio"],
        "verdict": "pass" if track10["headline"]["coverage_ratio"] < 1.0 else "fail",
        "source": evidence.cite("pjm_tc1_underfunded"),
        "note": "PJM TC1 underfunding exceeded all forfeited deposits: coverage below 100%.",
    }

    post_ia = milestones.post_agreement_withdrawal_share(df)["by_capacity"]
    lbnl = evidence.value("lbnl_2026_post_ia_withdrawn_capacity")
    checks["post_agreement_withdrawal"] = {
        "published": lbnl, "this_release": post_ia,
        "verdict": "fail" if abs(post_ia - lbnl) > 0.10 else "pass",
        "source": evidence.cite("lbnl_2026_post_ia_withdrawn_capacity"),
        "note": ("A DATA check, not a model check: this release records far fewer "
                 "agreement-signers withdrawing than Berkeley Lab's 2026 edition. "
                 "Either withdrawn signers lose their agreement dates in this "
                 "release, or the 2025 withdrawal wave explains the gap. Track 10 "
                 "brackets the consequence."),
    }

    timing = milestones.agreement_timing_by_cohort(df)
    recent = [c for c in timing if not c["right_censored"]][-1]
    checks["agreement_timing"] = {
        "published_2025_at_least_days": evidence.value("lbnl_2026_request_to_ia_days"),
        "pooled_median_used": track10["policy"]["agreement_day"],
        "recent_uncensored_cohort": recent,
        "verdict": "fail",
        "source": evidence.cite("lbnl_2026_request_to_ia_days"),
        "note": ("The pooled median understates current timing; the latest "
                 "uncensored cohort is already later, and 2025 exceeded three "
                 "years. Track 10 reports coverage at the recent-cohort timing."),
    }

    clustering = withdrawal_clustering(df)
    checks["withdrawal_clustering"] = {
        "real_range": clustering["real_range"],
        "model_range": clustering["model_range"],
        "published_range": clustering["published_range"],
        "verdict": "fail" if clustering["model_understates_clustering"] else "pass",
        "source": clustering["source"],
        "note": ("Expected to fail: the model draws withdrawal timing "
                 "independently, and real withdrawals arrive in bursts. Attack "
                 "(j) sweeps within-group correlation; the burst structure in "
                 "time is not modeled."),
        "by_region": clustering["by_region"],
    }

    not_testable = {
        "withdrawer_vs_stayer_costs": (
            f"SPP withdrawers' median {evidence.value('spp_disis2024_withdrawer_median'):.0f} "
            f"vs stayers' {evidence.value('spp_disis2024_stayer_median'):.0f} $/kW. The "
            "cost model is blind to outcomes by design; track 5 inverts this gap instead."),
        "status_conditional_costs": (
            f"Non-ISO withdrawn {evidence.value('lbnl_nonISO_withdrawn'):.0f} vs complete "
            f"{evidence.value('lbnl_nonISO_complete'):.0f} $/kW. Same reason."),
    }
    verdicts = [c["verdict"] for c in checks.values()]
    return {
        "checks": checks, "not_testable": not_testable,
        "n_checks": len(checks), "n_pass": verdicts.count("pass"),
        "n_fail": verdicts.count("fail"),
    }
