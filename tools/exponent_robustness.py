"""Report the headline results at more than one cost-curve exponent.

The scaling exponent is the one modeling choice that changes a headline rather
than a decimal, and the evidence about it is genuinely mixed:

    0.70  the conventional engineering value, and the repo default
    0.90  the value implied by Berkeley Lab's published relationship between
          solar network upgrade cost and project size

Rather than pick one and bury the other, both are computed and published. The
cost LEVEL is refitted at each exponent (see shared.calibration), so the two
columns differ only in gradient and the comparison is clean.

    python tools/exponent_robustness.py 0.70 0.90
    python tools/exponent_robustness.py 0.90 --merge   # add one column

Results land in results/exponent_robustness.json and are checked by
check_claims like any other number.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from queuetax.shared import calibration, validation  # noqa: E402
from queuetax.shared.data import queue_frame  # noqa: E402
from queuetax.tracks import track1_cluster_vs_serial as t1  # noqa: E402
from queuetax.tracks import track2_cascade as t2  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "exponent_robustness.json"


def column(df, exponent: float, n_draws: int = 100) -> dict:
    """Every exponent-sensitive headline, at one exponent with the level refit."""
    params, fit = calibration.fit_scale_for_exponent(df, exponent)

    paired = t1.paired_frame(df, params=params)
    totals = t1.system_totals(paired)
    test = t1.paired_test(paired)

    groups = t2.simulate(df, t2.CascadeConfig(n_draws=n_draws), params)
    head = t2.headline(groups)
    regional = t2.by_region(groups)["weighted_inflation_follows_upgrade"]

    score = validation.scorecard(df, params)
    return {
        "exponent": exponent,
        "calibration": fit,
        "track1_cluster_saving_share": totals["cluster_saving_share"],
        "track1_share_pays_more": test["share_pays_more_under_cluster"],
        "track1_share_pays_less": test["share_pays_less_under_cluster"],
        "track2_cascade_follows_upgrade": head["weighted_inflation_follows_upgrade"],
        "track2_cascade_restudy": head["weighted_inflation_restudy"],
        "track2_stranded_share": head["stranded_share_of_initial"],
        "track6_regional_spread_ratio": float(regional.max() / regional.min()),
        "validation_size_gradient_ratio": score["checks"]["size_gradient_ratio"]["value"],
        "validation_size_gradient_verdict": score["checks"]["size_gradient_ratio"]["verdict"],
        "validation_network_share": score["checks"]["network_share_of_total"]["value"],
        "validation_n_pass": score["n_pass"],
        "validation_n_fail": score["n_fail"],
    }


def summarize(columns: list[dict]) -> dict:
    """What survives the exponent choice and what does not."""
    by_exp = {c["exponent"]: c for c in columns}
    keys = [
        "track1_cluster_saving_share",
        "track1_share_pays_more",
        "track2_cascade_follows_upgrade",
        "track2_cascade_restudy",
        "track6_regional_spread_ratio",
    ]
    stability = {}
    for key in keys:
        values = [c[key] for c in columns]
        lo, hi = min(values), max(values)
        stability[key] = {
            "min": lo,
            "max": hi,
            "relative_range": float((hi - lo) / lo) if lo else float("nan"),
        }
    return {
        "columns": sorted(columns, key=lambda c: c["exponent"]),
        "exponents": sorted(by_exp),
        "stability": stability,
        "reading": (
            "Results whose relative range is small across the two exponents are "
            "safe to quote as single numbers. The cluster-saving share is not: "
            "it is the one headline that depends on which exponent is right, "
            "which is why the README states it as a range with the "
            "evidence-implied end favoured."
        ),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Headline results across cost-curve exponents")
    ap.add_argument("exponents", nargs="+", type=float)
    ap.add_argument("--merge", action="store_true", help="keep exponents already on file")
    ap.add_argument("--draws", type=int, default=100)
    args = ap.parse_args(argv)

    existing = []
    if args.merge and OUT.exists():
        existing = json.loads(OUT.read_text()).get("columns", [])

    df = queue_frame()
    columns = [c for c in existing if c["exponent"] not in set(args.exponents)]
    for exponent in args.exponents:
        print(f"computing exponent {exponent} ...", flush=True)
        columns.append(column(df, exponent, n_draws=args.draws))

    payload = summarize(columns)
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=2))
    for col in payload["columns"]:
        print(
            f"  exponent {col['exponent']:.2f}: saving "
            f"{col['track1_cluster_saving_share']:.1%}, cascade "
            f"{col['track2_cascade_follows_upgrade']:.2f}x, held-out checks "
            f"{col['validation_n_pass']} pass / {col['validation_n_fail']} fail"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
