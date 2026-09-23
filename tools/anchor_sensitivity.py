"""Re-run the headlines under both of Berkeley Lab's published withdrawn medians.

Berkeley Lab publishes PJM's withdrawn-project interconnection cost two ways:
the technical brief (Seel et al. 2023, the primary source) gives a median of
$244/kW, and the Lab's own news summary of that brief gives $156/kW, both with
the same $599/kW mean. Same mean, different median, one lab.

The cost model is calibrated to a pooled target built from those figures, so
the discrepancy moves the target: $103.7/kW derived under the news figure,
$145.2/kW under the brief's. This tool refits the cost model to each (both the
level and the tail, since a different target implies a different mean-to-median
ratio) and re-runs every headline, so the effect of the disagreement is a
published number rather than a footnote.

    python tools/anchor_sensitivity.py

Writes results/anchor_sensitivity.json, which check_claims verifies against.

The shipped calibration was set before the discrepancy was found, from an
eyeballed $110/kW that sits closest to the news figure. It is kept as the
default because the sensitivity below shows the choice moves no headline by
more than about five percent and changes none in direction or reading, while
switching would churn every documented figure for that. Anyone who prefers the
primary source can adopt it with the parameters this tool reports.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from queuetax.shared import calibration  # noqa: E402
from queuetax.shared.costgen import DEFAULT_PARAMS  # noqa: E402
from queuetax.shared.data import queue_frame  # noqa: E402
from queuetax.tracks import track1_cluster_vs_serial as t1  # noqa: E402
from queuetax.tracks import track2_cascade as t2  # noqa: E402
from queuetax.tracks import track10_penalty as t10  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "anchor_sensitivity.json"

HEADLINES = (
    "cascade_follows_upgrade",
    "cascade_restudy",
    "stranded_share",
    "penalty_coverage",
    "harm_keyed_flat_rate",
    "harm_escalation",
    "share_pays_more_under_cluster",
)


def headlines(df, params, draws: int = 80) -> dict:
    # Track 10 with phase assigned by who actually signed, as the track itself
    # now does. Using the config default here would silently reintroduce the
    # assumption that every long-tenure withdrawer had signed.
    from queuetax.shared import milestones

    signed = milestones.signed_share_after_agreement_milestone(df)["share"]
    head = t2.headline(t2.simulate(df, t2.CascadeConfig(n_draws=draws), params))
    cov = t10.coverage(
        t10.simulate(df, t10.PenaltyConfig(n_draws=draws, signed_share_long_tenure=signed), params)
    )
    harm = t10.harm_keyed_schedule(
        df,
        t10.PenaltyConfig(n_draws=max(draws // 2, 30), signed_share_long_tenure=signed),
        params,
    )
    paired = t1.paired_test(t1.paired_frame(df, params=params))
    return {
        "cascade_follows_upgrade": head["weighted_inflation_follows_upgrade"],
        "cascade_restudy": head["weighted_inflation_restudy"],
        "stranded_share": head["stranded_share_of_initial"],
        "penalty_coverage": cov["coverage_ratio"],
        "harm_keyed_flat_rate": float(sum(harm["flat_rate_range"]) / 2),
        "harm_escalation": harm["escalation_in_harm"],
        "share_pays_more_under_cluster": paired["share_pays_more_under_cluster"],
    }


def main() -> int:
    df = queue_frame()
    news = calibration.pooled_target(withdrawn_median=156.0)
    brief = calibration.pooled_target(withdrawn_median=244.0)

    print("shipped calibration ...", flush=True)
    shipped = headlines(df, DEFAULT_PARAMS)
    print("refitting to the technical brief's figure ...", flush=True)
    brief_params, fit = calibration.fit_to_target(
        df, brief["median_usd_per_kw"], brief["mean_usd_per_kw"]
    )
    primary = headlines(df, brief_params)

    change = {
        k: float((primary[k] - shipped[k]) / shipped[k]) if shipped[k] else float("nan")
        for k in HEADLINES
    }
    payload = {
        "published": calibration.PUBLISHED_PJM_BY_STATUS,
        "status_shares": calibration.PJM_STATUS_SHARES,
        "target_under_news_summary": news,
        "target_under_technical_brief": brief,
        "shipped_target_median": calibration.TARGET_MEDIAN_USD_PER_KW,
        "shipped_target_gap_from_its_own_derivation": float(
            calibration.TARGET_MEDIAN_USD_PER_KW / news["median_usd_per_kw"] - 1
        ),
        "brief_fit": fit,
        "level_change": float(brief_params.scale_usd / DEFAULT_PARAMS.scale_usd - 1),
        "headlines_shipped": shipped,
        "headlines_primary_source": primary,
        "relative_change": change,
        "largest_absolute_change": float(max(abs(v) for v in change.values())),
        "any_direction_changed": bool(
            any((primary[k] > 1) != (shipped[k] > 1)
                for k in ("cascade_follows_upgrade", "cascade_restudy"))
            or (primary["penalty_coverage"] >= 1) != (shipped["penalty_coverage"] >= 1)
            or (primary["share_pays_more_under_cluster"] >= 0.5)
            != (shipped["share_pays_more_under_cluster"] >= 0.5)
        ),
    }
    OUT.write_text(json.dumps(payload, indent=2))
    for k in HEADLINES:
        print(f"  {k:32s} {shipped[k]:8.4f} -> {primary[k]:8.4f}  ({change[k]:+.1%})")
    print(f"level moves {payload['level_change']:+.0%}; largest headline move "
          f"{payload['largest_absolute_change']:.1%}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
