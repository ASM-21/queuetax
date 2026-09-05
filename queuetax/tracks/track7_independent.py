"""Track 7 -- independent reproduction of track 2's headline.

Two implementations of the same tariff arithmetic, written differently, should
land on the same number. If they do not, the disagreement IS the finding until
it is resolved, and this module exists to make that disagreement visible
rather than to make the number look reproducible.

What is shared with track 2, deliberately, because these are INPUTS and not
the thing under test:

    the project population and its real queue dates, capacities and loci
    the cost curve parameters and the per-locus cost factor draws
    the withdrawal probabilities and the observed tenure distribution

What is written from scratch here, because this is the logic under test:

    queue sequencing and how much capacity each group finds left at its locus
    upgrade sizing
    the allocation arithmetic (a per-project dollar ledger, member by member,
    rather than vectorized share arrays)
    the withdrawal accounting and the aggregation into a headline

The style is deliberately different: track 2 works in (draws x members)
matrices, this one keeps an explicit dollar ledger and walks members in a
Python loop, which is slow and hard to get subtly wrong in the same way.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

import numpy as np
import pandas as pd

from ..shared import hazard
from ..shared.costgen import DEFAULT_PARAMS, CostParams, locus_cost_factor


@dataclass
class LedgerConfig:
    n_draws: int = 60
    scope_day: float = 547.0
    seed: int = 20260904
    min_group_size: int = 2
    regions: tuple[str, ...] = ("PJM",)
    group_col: str = "cluster_key"


def _rng(seed: int, key: str) -> np.random.Generator:
    h = hashlib.blake2b(f"{seed}::{key}".encode(), digest_size=8).digest()
    return np.random.default_rng(int.from_bytes(h, "big"))


def _upgrade_price(need_mw: float, locus: str, params: CostParams) -> float:
    """Cost curve, written out here rather than imported, so a change to the
    formula has to be made in two places to pass this track's test."""
    if need_mw <= 0:
        return 0.0
    base = params.fixed_usd + params.scale_usd * (need_mw**params.exponent)
    return base * locus_cost_factor(locus, params)


def build_ledger_groups(
    df: pd.DataFrame, cfg: LedgerConfig, params: CostParams = DEFAULT_PARAMS
) -> list[dict]:
    """Walk each locus in date order and record what each study group inherits.

    Written as an explicit accumulator over sorted records rather than with
    groupby, so the sequencing logic does not share code with cost_model.
    """
    work = df[df["region"].isin(cfg.regions)] if cfg.regions else df
    cols = ["project_id", "locus", "region", "mw", "q_date", "locus_headroom_mw", cfg.group_col]
    records = work[cols].sort_values(["locus", "q_date", "project_id"]).to_dict("records")

    by_locus: dict[str, list[dict]] = {}
    for rec in records:
        by_locus.setdefault(rec["locus"], []).append(rec)

    groups = []
    for locus, rows in by_locus.items():
        available = float(rows[0]["locus_headroom_mw"])
        used = 0.0
        ordered_keys: list[str] = []
        members: dict[str, list[dict]] = {}
        for rec in rows:
            key = str(rec[cfg.group_col])
            if key not in members:
                members[key] = []
                ordered_keys.append(key)
            members[key].append(rec)
        for key in ordered_keys:
            block = members[key]
            group_mw = sum(r["mw"] for r in block)
            left = available - used
            if left < 0:
                left = 0.0
            shortfall = used + group_mw - available
            if shortfall < 0:
                shortfall = 0.0
            groups.append(
                {
                    "key": key,
                    "locus": locus,
                    "region": block[0]["region"],
                    "mw": [float(r["mw"]) for r in block],
                    "ids": [r["project_id"] for r in block],
                    "left_mw": float(left),
                    "shortfall_mw": float(shortfall),
                }
            )
            available += shortfall
            used += group_mw
    return groups


def _postage_stamp_ledger(cost: float, mw: list[float], keep: list[bool]) -> list[float]:
    """Split a cost pro rata by capacity across kept members, one at a time."""
    total = sum(m for m, k in zip(mw, keep) if k)
    out = []
    for m, k in zip(mw, keep):
        out.append(cost * (m / total) if (k and total > 0) else 0.0)
    return out


def simulate(
    df: pd.DataFrame, cfg: LedgerConfig | None = None, params: CostParams = DEFAULT_PARAMS
) -> dict:
    """Reproduce track 2's dollar-weighted cascade with independent arithmetic."""
    cfg = cfg or LedgerConfig()
    probs = (
        df[df["q_year"] <= 2018]
        .query("outcome in ['withdrawn', 'completed']")
        .groupby("region")["outcome"]
        .apply(lambda s: float((s == "withdrawn").mean()))
        .to_dict()
    )
    samplers, _ = hazard.region_tenure_samplers(df)
    groups = build_ledger_groups(df, cfg, params)

    initial_total = 0.0
    paid_committed = 0.0
    paid_restudy = 0.0
    n_groups = 0

    for g in groups:
        k = len(g["mw"])
        if k < cfg.min_group_size or g["shortfall_mw"] <= 0:
            continue
        n_groups += 1
        rng = _rng(cfg.seed, g["key"])
        p = probs.get(g["region"], 0.75)
        sampler = samplers[g["region"]]

        for _ in range(cfg.n_draws):
            withdrew = [bool(rng.random() < p) for _ in range(k)]
            tenure = sampler.sample(k, rng)
            in_scope = [
                not (w and t <= cfg.scope_day) for w, t in zip(withdrew, tenure)
            ]
            survives = [not w for w in withdrew]
            if not any(survives):
                continue

            scoped_mw = sum(m for m, s in zip(g["mw"], in_scope) if s)
            need0 = max(scoped_mw - g["left_mw"], 0.0)
            cost0 = _upgrade_price(need0, g["locus"], params)
            initial = _postage_stamp_ledger(cost0, g["mw"], in_scope)

            surviving_mw = sum(m for m, s in zip(g["mw"], survives) if s)
            need1 = max(surviving_mw - g["left_mw"], 0.0)
            cost1 = _upgrade_price(need1, g["locus"], params)

            committed = _postage_stamp_ledger(cost0, g["mw"], survives)
            restudied = _postage_stamp_ledger(cost1, g["mw"], survives)

            for i in range(k):
                if survives[i]:
                    initial_total += initial[i]
                    paid_committed += committed[i]
                    paid_restudy += restudied[i]

    return {
        "engine": "independent_ledger",
        "regions": list(cfg.regions),
        "n_groups": n_groups,
        "n_draws": cfg.n_draws,
        "weighted_inflation_follows_upgrade": paid_committed / initial_total,
        "weighted_inflation_restudy": paid_restudy / initial_total,
        "initial_survivor_usd_total": initial_total,
    }


def compare_with_track2(
    df: pd.DataFrame,
    cfg: LedgerConfig | None = None,
    params: CostParams = DEFAULT_PARAMS,
    tolerance: float = 0.03,
) -> dict:
    """Run both engines on the same population and report the gap."""
    from . import track2_cascade

    cfg = cfg or LedgerConfig()
    mine = simulate(df, cfg, params)
    t2cfg = track2_cascade.CascadeConfig(
        n_draws=cfg.n_draws,
        scope_day=cfg.scope_day,
        rule="postage_stamp",
        seed=cfg.seed,
        min_group_size=cfg.min_group_size,
        regions=cfg.regions,
        group_col=cfg.group_col,
    )
    theirs = track2_cascade.headline(track2_cascade.simulate(df, t2cfg, params))

    out = {"tolerance": tolerance, "independent": mine, "track2": theirs, "gaps": {}}
    agree = True
    for name in ("follows_upgrade", "restudy"):
        a = mine[f"weighted_inflation_{name}"]
        b = theirs[f"weighted_inflation_{name}"]
        rel = abs(a - b) / b
        out["gaps"][name] = {
            "independent": a,
            "track2": b,
            "relative_gap": float(rel),
            "within_tolerance": bool(rel <= tolerance),
        }
        agree = agree and rel <= tolerance
    out["agree"] = bool(agree)
    return out


def run(df: pd.DataFrame, params: CostParams = DEFAULT_PARAMS) -> dict:
    return compare_with_track2(df, params=params)
