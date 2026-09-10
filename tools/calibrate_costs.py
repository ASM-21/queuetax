"""Fit the two free cost parameters to LBNL's published PJM statistics.

Fitted:
    scale_usd    sets the LEVEL, targeted on the pooled median $/kW
    locus_sigma  sets the TAIL, targeted on the pooled mean/median ratio

Held out (never used in the fit, checked afterwards in track 1's report):
    the roughly two-fold rise in PJM complete-project costs from the
    2000-2019 era to 2020-2022. The model has no time trend; if congestion
    growth reproduces the rise, that is evidence the mechanism is right.

Run: python tools/calibrate_costs.py
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from queuetax.shared import calibration, cost_model, costgen, ingest

# Single source of truth: shared.calibration owns the targets, so the level
# solver used here and the per-exponent refit used by tools/exponent_robustness
# cannot drift apart. They are pooled targets for PJM requests entering
# 2020-2024, built from LBNL's published per-status figures weighted by PJM's
# observed status shares.
TARGET_MEDIAN = calibration.TARGET_MEDIAN_USD_PER_KW
TARGET_MEAN = calibration.TARGET_MEAN_USD_PER_KW


def pjm_stats(params: costgen.CostParams, df) -> dict:
    work = costgen.attach_cost_inputs(df, params)
    work["cluster_key"] = ingest.assign_cluster_windows(work)
    res = cost_model.run_study(work, method="cluster", rule="postage_stamp", params=params)
    a = res.assignments
    recent = a[a["q_year"] >= 2020]
    early = a[a["q_year"] <= 2019]
    return {
        "median": float(recent["cost_per_kw"].median()),
        "mean": float(recent["cost_per_kw"].mean()),
        "early_mean": float(early["cost_per_kw"].mean()),
        "early_median": float(early["cost_per_kw"].median()),
    }


def main() -> None:
    df = ingest.load_queue()
    pjm = df[df["region"] == "PJM"].copy()

    # 1. sigma from the mean/median ratio, which the level parameter does not move.
    best = None
    for sigma in np.arange(0.6, 2.01, 0.1):
        p = costgen.DEFAULT_PARAMS.with_(locus_sigma=float(sigma))
        s = pjm_stats(p, pjm)
        ratio = s["mean"] / s["median"]
        err = abs(ratio - TARGET_MEAN / TARGET_MEDIAN)
        if best is None or err < best[0]:
            best = (err, float(sigma), ratio)
        print(f"sigma={sigma:.2f} median={s['median']:.1f} mean={s['mean']:.1f} ratio={ratio:.2f}")
    sigma = best[1]

    # 2. level: median scales close to linearly in scale_usd, so one secant step
    #    plus a short refinement is enough.
    scale = costgen.DEFAULT_PARAMS.scale_usd
    for _ in range(6):
        p = costgen.DEFAULT_PARAMS.with_(locus_sigma=sigma, scale_usd=float(scale))
        s = pjm_stats(p, pjm)
        print(f"scale={scale:,.0f} median={s['median']:.1f} mean={s['mean']:.1f}")
        if abs(s["median"] - TARGET_MEDIAN) < 1.5:
            break
        scale *= TARGET_MEDIAN / s["median"]

    final = costgen.DEFAULT_PARAMS.with_(locus_sigma=sigma, scale_usd=float(scale))
    s = pjm_stats(final, pjm)
    out = {
        "locus_sigma": sigma,
        "scale_usd": float(scale),
        "fixed_usd": final.fixed_usd,
        "exponent": final.exponent,
        "headroom_median_mw": final.headroom_median_mw,
        "fitted": {"median_usd_per_kw": s["median"], "mean_usd_per_kw": s["mean"]},
        "targets": {"median_usd_per_kw": TARGET_MEDIAN, "mean_usd_per_kw": TARGET_MEAN},
        "held_out_check": {
            "early_mean_usd_per_kw": s["early_mean"],
            "recent_over_early_mean": s["mean"] / s["early_mean"],
            "lbnl_reported_rise": 84.0 / 42.0,
        },
    }
    Path("results").mkdir(exist_ok=True)
    Path("results/calibration.json").write_text(json.dumps(out, indent=2))
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
