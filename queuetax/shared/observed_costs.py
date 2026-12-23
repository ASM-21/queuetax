"""Substitute observed project-level costs for the modeled ones.

This module is the seam. Every dollar figure in QueueTax is generated, because
Berkeley Lab's public project-level cost workbooks sit on a host outside the
build environment's network allowlist. That is the repository's central
limitation and the first item on its roadmap, and it is a limitation of the
sandbox rather than of the data: tools/fetch_cost_data.py has the exact URLs
and tools/fit_observed_costs.py wraps this module for them. If you can reach that data, or
have any comparable project-level cost table, this module is how you replace
the modeled dollars without touching a track.

WHAT YOU NEED

A CSV, one row per interconnection request, with at least:

    entity              transmission provider, matching the LBNL `entity` field
    q_id                queue identifier, matching the LBNL `q_id` field
    network_cost_usd    assigned network upgrade cost for that request

and optionally:

    poi_cost_usd        direct-assignment interconnection facilities cost
    mw                  capacity, used only to cross-check the join

Berkeley Lab's interconnection cost workbooks carry all of these under
different column names; `COLUMN_ALIASES` below maps the common spellings, and
`load_observed_costs` will tell you which of your columns it did not recognize
rather than silently dropping them.

WHAT HAPPENS THEN

Observed costs give you a LEVEL, not a cost function. Tracks 1, 2, 4, 6 and 10
ask counterfactual questions -- what would this project have been assigned
under a different rule, what happens to the group when a member leaves -- and
those need a function C(capacity) that can be evaluated at capacities nobody
observed. So the substitution is a fit, not a lookup:

    fit_cost_curve()    fits the engineering cost curve to your observed costs,
                        replacing the calibration to published summary
                        statistics that the repo ships with

That is a genuine upgrade even though it is not a drop-in replacement: the
curve is then anchored to measured dollars in your population rather than to
four published aggregates, and every downstream number inherits it.

    from queuetax.shared import observed_costs
    costs = observed_costs.load_observed_costs("mycosts.csv")
    params, report = observed_costs.fit_cost_curve(queue_frame(), costs)
    # then pass `params` to any track, or set QUEUETAX_COST_PARAMS

`report` tells you how much of your data was joinable, what the fit residuals
look like, and whether the fitted curve is materially different from the
shipped one. Read it before trusting the results; a 12% join rate produces a
confident-looking number from almost nothing.
"""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

import numpy as np
import pandas as pd

from .costgen import DEFAULT_PARAMS, CostParams
from .schema import as_text

#: Column spellings seen in published cost tables, mapped to canonical names.
COLUMN_ALIASES = {
    "entity": ["entity", "transmission_provider", "provider", "region_entity"],
    "q_id": ["q_id", "queue_id", "queue_position", "project_id", "request_id"],
    "network_cost_usd": [
        "network_cost_usd", "network_upgrade_cost", "network_upgrade_costs",
        "nu_cost", "network_costs", "total_network_upgrade_cost",
    ],
    "poi_cost_usd": [
        "poi_cost_usd", "interconnection_facilities_cost", "if_cost",
        "poi_cost", "direct_assignment_cost",
    ],
    "mw": ["mw", "capacity_mw", "mw1", "nameplate_mw"],
}

REQUIRED = ("entity", "q_id", "network_cost_usd")


def _canonicalize(df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    lower = {c.lower().strip(): c for c in df.columns}
    out = pd.DataFrame(index=df.index)
    used = set()
    for canonical, aliases in COLUMN_ALIASES.items():
        for alias in aliases:
            if alias in lower:
                out[canonical] = df[lower[alias]]
                used.add(lower[alias])
                break
    unrecognized = [c for c in df.columns if c not in used]
    return out, unrecognized


def load_observed_costs(path: str | Path) -> pd.DataFrame:
    """Read a project-level cost table and report what was not understood."""
    raw = pd.read_csv(path)
    costs, unrecognized = _canonicalize(raw)
    missing = [c for c in REQUIRED if c not in costs.columns]
    if missing:
        raise ValueError(
            f"{path}: missing required columns {missing}. Recognized aliases are "
            f"{ {k: v for k, v in COLUMN_ALIASES.items() if k in missing} }. "
            f"Columns present but not recognized: {unrecognized}"
        )
    if unrecognized:
        print(f"[observed_costs] ignoring unrecognized columns: {unrecognized}")
    costs["entity"] = as_text(costs["entity"]).str.strip()
    costs["q_id"] = as_text(costs["q_id"]).str.strip()
    for col in ("network_cost_usd", "poi_cost_usd", "mw"):
        if col in costs.columns:
            costs[col] = pd.to_numeric(costs[col], errors="coerce")
    return costs[costs["network_cost_usd"].notna() & (costs["network_cost_usd"] > 0)]


def join_to_queue(queue: pd.DataFrame, costs: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Attach observed costs to the queue frame and report the join quality.

    The join is on transmission provider plus queue identifier, which is what
    published cost tables key on. LBNL queue identifiers are not unique across
    providers, which is why the entity is part of the key.
    """
    left = queue.copy()
    left["_entity"] = as_text(left["entity"]).str.strip()
    left["_q_id"] = as_text(left["q_id"]).str.strip()
    right = costs.rename(columns={"entity": "_entity", "q_id": "_q_id"})
    right = right.drop_duplicates(subset=["_entity", "_q_id"], keep="first")

    merged = left.merge(right, on=["_entity", "_q_id"], how="left", suffixes=("", "_obs"))
    matched = merged["network_cost_usd"].notna()
    report = {
        "n_queue": int(len(queue)),
        "n_costs": int(len(costs)),
        "n_matched": int(matched.sum()),
        "join_rate_of_queue": float(matched.mean()),
        "join_rate_of_costs": float(matched.sum() / max(len(costs), 1)),
        "matched_regions": sorted(merged.loc[matched, "region"].unique().tolist()),
        "matched_mw_share": float(
            merged.loc[matched, "mw"].sum() / max(queue["mw"].sum(), 1e-9)
        ),
    }
    if "mw_obs" in merged.columns:
        both = matched & merged["mw_obs"].notna()
        if both.any():
            rel = (merged.loc[both, "mw_obs"] - merged.loc[both, "mw"]).abs() / merged.loc[
                both, "mw"
            ].clip(lower=1e-9)
            report["capacity_mismatch_rate"] = float((rel > 0.05).mean())
    return merged[matched].copy(), report


def fit_cost_curve(
    queue: pd.DataFrame,
    costs: pd.DataFrame,
    base: CostParams = DEFAULT_PARAMS,
    min_join_rate: float = 0.02,
) -> tuple[CostParams, dict]:
    """Fit the engineering cost curve to observed project-level costs.

    The curve is cost per project as a function of assigned capacity. Taking
    logs makes it linear, so the exponent and scale come from an ordinary least
    squares fit on log capacity, and the lognormal spread of the locus factor
    comes from the residual standard deviation. The fixed mobilization term is
    carried over from the shipped parameters, because a per-project table
    cannot identify it: it is a property of an upgrade, not of a request.

    Returns the fitted parameters and a report. The report is not optional
    reading. A cost table covering 3% of the queue will still produce a fit.
    """
    matched, report = join_to_queue(queue, costs)
    if report["join_rate_of_queue"] < min_join_rate:
        raise ValueError(
            f"only {report['join_rate_of_queue']:.1%} of the queue matched a cost "
            f"record, below the {min_join_rate:.1%} floor. Check that the entity "
            "and q_id spellings match the LBNL fields."
        )

    mw = matched["mw"].to_numpy(float)
    cost = matched["network_cost_usd"].to_numpy(float)
    keep = (mw > 0) & (cost > 0)
    x = np.log(mw[keep])
    y = np.log(cost[keep])
    slope, intercept = np.polyfit(x, y, 1)
    residual = y - (slope * x + intercept)

    fitted = base.with_(
        exponent=float(slope),
        scale_usd=float(np.exp(intercept)),
        locus_sigma=float(residual.std(ddof=1)),
    )
    per_kw = cost[keep] / (mw[keep] * 1000.0)
    report.update(
        {
            "n_fitted": int(keep.sum()),
            "fitted_exponent": fitted.exponent,
            "fitted_scale_usd": fitted.scale_usd,
            "fitted_locus_sigma": fitted.locus_sigma,
            "shipped_exponent": base.exponent,
            "shipped_scale_usd": base.scale_usd,
            "shipped_locus_sigma": base.locus_sigma,
            "r_squared": float(1 - residual.var(ddof=1) / y.var(ddof=1)),
            "observed_median_usd_per_kw": float(np.median(per_kw)),
            "observed_mean_usd_per_kw": float(per_kw.mean()),
            "fixed_usd_not_identified": (
                "carried over from the shipped parameters; a per-project table "
                "cannot identify a per-upgrade mobilization cost"
            ),
            "exponent_moved_materially": bool(abs(fitted.exponent - base.exponent) > 0.05),
        }
    )
    return fitted, report


def params_from_env() -> CostParams | None:
    """Load cost parameters from QUEUETAX_COST_PARAMS, if set.

    Lets a whole pipeline run against a fitted curve without editing code:

        python -c "...fit_cost_curve...; json.dump(asdict(params), open('p.json','w'))"
        QUEUETAX_COST_PARAMS=p.json python -m queuetax.run_all
    """
    import os

    path = os.environ.get("QUEUETAX_COST_PARAMS")
    if not path:
        return None
    payload = json.loads(Path(path).read_text())
    known = {k: v for k, v in payload.items() if k in asdict(DEFAULT_PARAMS)}
    return DEFAULT_PARAMS.with_(**known)


def write_params(params: CostParams, path: str | Path) -> Path:
    """Serialize fitted parameters for QUEUETAX_COST_PARAMS."""
    path = Path(path)
    path.write_text(json.dumps(asdict(params), indent=2))
    return path
