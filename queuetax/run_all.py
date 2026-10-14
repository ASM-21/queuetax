"""Run every track and write results/ and figures/.

    python -m queuetax.run_all            # everything
    python -m queuetax.run_all --tracks 1 2 6
    python -m queuetax.run_all --quick    # fewer Monte Carlo draws, for CI

Each track writes results/trackN_*.json. tools/check_claims.py reads those
files and refuses to pass if the prose in README.md or FINDINGS.md has drifted
from them.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from .shared import costgen, observed_costs, plotting, validation
from .shared.data import queue_frame
from .tracks import track1_cluster_vs_serial as t1
from .tracks import track2_cascade as t2
from .tracks import track3_readiness as t3
from .tracks import track4_technology as t4
from .tracks import track5_cost_hazard as t5
from .tracks import track6_regional as t6
from .tracks import track7_independent as t7
from .tracks import track8_falsification as t8
from .tracks import track9_utility as t9
from .tracks import track10_penalty as t10

RESULTS = Path(__file__).resolve().parents[1] / "results"


def _write(name: str, payload: dict) -> Path:
    RESULTS.mkdir(exist_ok=True)
    path = RESULTS / name
    path.write_text(json.dumps(payload, indent=2, default=_json_default))
    return path


def _json_default(obj):
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating,)):
        return float(obj)
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    if isinstance(obj, pd.Timestamp):
        return obj.isoformat()
    raise TypeError(f"not JSON serializable: {type(obj)}")


def run_track0(df: pd.DataFrame) -> dict:
    """Dataset provenance and the two ingest traps, recorded as numbers."""
    from .shared import hazard, ingest, milestones

    payload = {
        "input": ingest.input_fingerprint(),
        "n_requests": int(len(df)),
        "n_loci": int(df["locus"].nunique()),
        "n_regions": int(df["region"].nunique()),
        "q_year_range": [int(df["q_year"].min()), int(df["q_year"].max())],
        "total_gw": float(df["mw"].sum() / 1000.0),
        "outcome_shares": df["outcome"].value_counts(normalize=True).round(4).to_dict(),
        "mature_cohort_rates": ingest.cohort_outcome_rates(df).round(4).to_dict(),
        "withdrawal_probability_resolved_mature": hazard.withdrawal_probability(df),
        "withdrawal_probability_by_region": {
            k: float(v) for k, v in hazard.withdrawal_probability(df, by=["region"]).items()
        },
        "dated_subsample_bias": hazard.dated_subsample_bias(df),
        "share_with_real_cluster_label": float(df["real_cluster_key"].notna().mean()),
        "technology_shares": df["technology"].value_counts(normalize=True).round(4).to_dict(),
        "observed_milestones": milestones.summary(df),
    }
    return payload


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="Run the QueueTax pipeline")
    ap.add_argument("--tracks", nargs="*", default=None, help="subset, e.g. --tracks 1 2 8")
    ap.add_argument("--quick", action="store_true", help="fewer draws, for CI")
    args = ap.parse_args(argv)

    draws = 40 if args.quick else 200
    want = set(args.tracks) if args.tracks else {str(i) for i in range(11)}
    params = observed_costs.params_from_env() or costgen.DEFAULT_PARAMS
    if params is not costgen.DEFAULT_PARAMS:
        print(
            "using cost parameters from QUEUETAX_COST_PARAMS: "
            f"exponent={params.exponent:.3f} scale={params.scale_usd:,.0f}"
        )
    t_start = time.time()

    from .shared import ingest

    df = queue_frame(params)
    source = ingest.input_fingerprint()
    print(f"loaded {len(df):,} interconnection requests from {source['file']} "
          f"(sha256 {source['sha256'][:12]})")
    if not source["matches_pinned"]:
        print("[warn] this is not the pinned workbook in data/queue_source.json; "
              "documented figures will not verify against these results")

    # Recorded so check_claims can refuse to verify documented figures against
    # a reduced-draw run. Quick mode moves Monte Carlo numbers by more than the
    # guard's tolerances, which would otherwise surface as a confusing wall of
    # drifted claims rather than "you ran the fast pipeline".
    # Written twice: "running" now, "finished" only after the last track. An
    # earlier version wrote the marker once, at the start, so a run killed
    # partway through left results/ claiming a complete run that never
    # happened, and the claims guard accepted it. That happened in practice.
    mode = {
        "quick": bool(args.quick),
        "cascade_draws": draws,
        "tracks": sorted(want),
        "complete": args.tracks is None,
        "status": "running",
        # Which workbook produced these results. The guard compares it with
        # the pin, so results from any other file cannot verify the docs.
        "input": source,
    }
    _write("run_mode.json", mode)

    if "0" in want:
        _write("track0_data.json", run_track0(df))
        score = validation.scorecard(df, params)
        _write("validation.json", score)
        print(
            f"track 0 (provenance) written; held-out cost checks: "
            f"{score['n_pass']} pass, {score['n_near_miss']} near miss, "
            f"{score['n_fail']} fail"
        )

    if "1" in want:
        t0 = time.time()
        paired = t1.paired_frame(df, params=params)
        payload = {
            "paired_test_postage_stamp": t1.paired_test(paired),
            "system_totals": t1.system_totals(paired),
            "distribution_shift": t1.distribution_shift(paired).to_dict("records"),
            "by_rule": t1.rule_comparison(df, params=params).to_dict("records"),
            "real_cluster_check": t1.real_cluster_check(df, params=params),
        }
        _write("track1_cluster_vs_serial.json", payload)
        plotting.fig_track1_distribution(paired)
        print(f"track 1 done in {time.time() - t0:.0f}s")

    groups = None
    if {"2", "6", "9"} & want:
        cfg = t2.CascadeConfig(n_draws=draws)
        t0 = time.time()
        groups = t2.simulate(df, cfg, params)
        print(f"cascade simulated over {len(groups):,} study groups in {time.time() - t0:.0f}s")

    if "2" in want:
        by_surv = t2.by_withdrawal_rate(groups)
        by_depth = t2.by_queue_depth(groups)
        light = t2.CascadeConfig(n_draws=max(draws // 4, 20))
        payload = {
            "config": {
                "n_draws": draws,
                "scope_day": t2.CascadeConfig().scope_day,
                "rule": t2.CascadeConfig().rule,
                "probability_basis": t2.CascadeConfig().probability_basis,
            },
            "headline": t2.headline(groups),
            "by_queue_depth": by_depth.to_dict("records"),
            "by_survivor_share": by_surv.to_dict("records"),
            "dollar_coverage": t2.dollar_coverage(df, light, params),
            "scope_day_sensitivity": t2.scope_day_sensitivity(df, light, params).to_dict("records"),
            "seed_uncertainty": t2.seed_uncertainty(df, light, params),
            # ROADMAP 3.8. Twice the headline draws: the question is about a
            # 95th percentile, and tails need more draws than means.
            "withdrawal_bursts": t2.withdrawal_bursts(
                df, t2.CascadeConfig(n_draws=2 * draws), params
            ),
        }
        _write("track2_cascade.json", payload)
        plotting.fig_track2_cascade(by_surv, by_depth)
        plotting.fig_track2_bursts(payload["withdrawal_bursts"])
        print(
            "track 2 done; bursts move the system's 95th-percentile stranded share by "
            f"{payload['withdrawal_bursts']['system_p95_rise'] * 100:+.1f} points"
        )

    if "3" in want:
        t0 = time.time()
        payload = t3.run(df, n_draws=10 if args.quick else 40)
        _write("track3_readiness.json", payload)
        plotting.fig_track3_readiness(payload)
        print(f"track 3 done in {time.time() - t0:.0f}s")

    if "4" in want:
        t0 = time.time()
        payload = t4.run(df, params=params)
        _write("track4_technology.json", payload)
        plotting.fig_track4_technology(
            pd.DataFrame(payload["regime_interaction_test"]["by_technology"])
        )
        print(f"track 4 done in {time.time() - t0:.0f}s")

    if "5" in want:
        t0 = time.time()
        payload = t5.run(df, params=params)
        _write("track5_cost_hazard.json", payload)
        plotting.fig_track5_hazard(payload["cox_real_covariates"])
        print(f"track 5 done in {time.time() - t0:.0f}s")

    if "6" in want:
        table = t2.by_region(groups)
        payload = {
            "table": table.to_dict("records"),
            "generality": t6.generality(table),
            "generality_restudy": t6.generality(table, treatment="restudy"),
            "structural_predictors": t6.structural_predictors(table),
            "regions_with_borrowed_timing": table.loc[
                table["timing_borrowed"], "region"
            ].tolist(),
        }
        _write("track6_regional.json", payload)
        plotting.fig_track6_regional(table)
        print("track 6 done")

    if "7" in want:
        t0 = time.time()
        cfg = t7.LedgerConfig(n_draws=30 if args.quick else 60)
        payload = t7.compare_with_track2(df, cfg, params)
        _write("track7_independent.json", payload)
        print(f"track 7 done in {time.time() - t0:.0f}s, agree={payload['agree']}")

    if "9" in want:
        t0 = time.time()
        payload = t9.run(
            df, groups=groups, regional_table=t2.by_region(groups), params=params,
            n_permutations=100 if args.quick else 300,
        )
        _write("track9_utility.json", payload)
        plotting.fig_track9_utility(payload)
        print(
            f"track 9 done in {time.time() - t0:.0f}s, "
            f"{payload['n_utilities_reported']} utilities, "
            f"{payload['permutation_null']['share_of_variance_real']:.0%} of spread real"
        )

    if "10" in want:
        t0 = time.time()
        payload = t10.run(df, params=params, n_draws=60 if args.quick else 200)
        _write("track10_penalty.json", payload)
        plotting.fig_track10_penalty(payload)
        print(
            f"track 10 done in {time.time() - t0:.0f}s, penalties cover "
            f"{payload['headline']['coverage_ratio']:.0%} of the cost shift"
        )

    # Mechanism checks against published 2024-2026 outcomes. Reads the results
    # tracks 2 and 10 just wrote, so it runs whenever either was regenerated.
    if {"2", "10"} & want and (RESULTS / "track2_cascade.json").exists() \
            and (RESULTS / "track10_penalty.json").exists():
        from .shared import external_validation

        payload = external_validation.scorecard(
            df,
            json.loads((RESULTS / "track2_cascade.json").read_text()),
            json.loads((RESULTS / "track10_penalty.json").read_text()),
        )
        _write("external_validation.json", payload)
        print(
            f"external validation: {payload['n_pass']} pass, {payload['n_fail']} fail "
            f"of {payload['n_checks']} mechanism checks"
        )

    if "8" in want:
        t0 = time.time()
        payload = t8.run(df, params=params, n_draws=30 if args.quick else 60)
        _write("track8_falsification.json", payload)
        print(
            f"track 8 done in {time.time() - t0:.0f}s, "
            f"{payload['n_survived']}/{payload['n_attacks']} claims survived"
        )

    mode["status"] = "finished"
    mode["seconds"] = round(time.time() - t_start)
    _write("run_mode.json", mode)
    print(f"total {time.time() - t_start:.0f}s")


if __name__ == "__main__":
    main()
