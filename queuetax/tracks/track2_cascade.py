"""Track 2 -- cost re-allocation on withdrawal (the Order 2023 problem).

Question: when an earlier-queue project withdraws after upgrades are scoped
but before they are built, how much of its assigned network upgrade cost lands
on the projects behind it?

What is real here: the project population, the study groups those projects
actually fall into, the probability that a request withdraws (from STATUS on
mature cohorts) and the distribution of time from request to withdrawal (from
reported withdrawal dates). What is modeled: the dollars, and the tariff's
treatment of a stranded share.

Timing is the whole game. A project that withdraws before its group's upgrade
is scoped costs nobody anything; it simply never enters the study. A project
that withdraws after scoping leaves a hole. Because the real withdrawal hazard
is not flat over queue tenure, using a single average withdrawal probability
would smear withdrawals evenly across time and understate how many land in the
window that matters.

Three treatments bracket what a tariff can do with the hole:

    sunk_stays       survivors keep their original shares, the transmission
                     owner eats the difference (in practice, ratepayers)
    restudy          the upgrade is re-sized to the survivors and re-priced,
                     so survivors lose the withdrawn projects' economies of
                     scale but not their dollars
    follows_upgrade  the upgrade is already committed at its original size and
                     survivors split all of it
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field, replace

import numpy as np
import pandas as pd

from ..shared import hazard
from ..shared.cost_model import StudyGroup, enumerate_groups
from ..shared.costgen import DEFAULT_PARAMS, CostParams, locus_cost_factor

TREATMENTS = ("sunk_stays", "restudy", "follows_upgrade")


@dataclass
class CascadeConfig:
    """Assumptions that move the answer, all stated in one place."""

    #: Draws per study group.
    n_draws: int = 200
    #: Days from request to a firm scoped upgrade cost. Anchored, not asserted:
    #: the observed median time from request to interconnection agreement is
    #: 792 days (shared.milestones), and the cost estimate that drives
    #: withdrawal decisions arrives before the agreement, so the defensible
    #: window runs from roughly one study cycle to that 792-day upper bound.
    #: 547 sits inside it. The headline is quoted as a range across the whole
    #: window because this parameter moves it more than any other; see
    #: scope_day_sensitivity below.
    scope_day: float = 547.0
    rule: str = "postage_stamp"
    seed: int = 20260904
    min_group_size: int = 2
    #: Multiplier on observed withdrawal tenures, used by track 8 to test what
    #: happens if withdrawals in unreported regions run later than reported.
    tenure_shift: float = 1.0
    #: Denominator for withdrawal probability. "resolved" conditions on
    #: requests that reached an outcome; "all_mature" counts still-active
    #: mature requests as non-withdrawals and is a lower bound.
    probability_basis: str = "resolved"
    mature_through: int = 2018
    regions: tuple[str, ...] | None = None
    group_col: str = "cluster_key"
    exponent_override: float | None = None
    #: Within-group correlation of withdrawal, as a Gaussian copula parameter.
    #: Zero means projects withdraw independently, which is what this repo
    #: assumed until Heidari (2026) showed empirically that withdrawals cluster
    #: in time and within technology categories. Marginal withdrawal rates are
    #: preserved exactly at any value.
    withdrawal_correlation: float = 0.0
    treatments: tuple[str, ...] = field(default=TREATMENTS)


def _group_rng(seed: int, key: str) -> np.random.Generator:
    digest = hashlib.blake2b(f"{seed}::{key}".encode(), digest_size=8).digest()
    return np.random.default_rng(int.from_bytes(digest, "big"))


def _withdrawal_probabilities(df: pd.DataFrame, cfg: CascadeConfig) -> dict[str, float]:
    mature = df[df["q_year"] <= cfg.mature_through]
    if cfg.probability_basis == "resolved":
        pool = mature[mature["outcome"].isin(["withdrawn", "completed"])]
    elif cfg.probability_basis == "all_mature":
        pool = mature
    else:
        raise ValueError(f"unknown probability_basis {cfg.probability_basis!r}")
    return (
        pool.groupby("region")["outcome"]
        .apply(lambda s: float((s == "withdrawn").mean()))
        .to_dict()
    )


def _shares(mw: np.ndarray, mask: np.ndarray, free: float, rule: str) -> np.ndarray:
    """Allocation shares for each draw, over the members selected by `mask`.

    Vectorized twin of cost_model.allocate: same rules, (n_draws, k) at a time.
    Track 7 checks a single-draw path against cost_model.allocate directly.
    """
    eff = mw[None, :] * mask
    total = eff.sum(axis=1, keepdims=True)
    pro_rata = np.divide(eff, total, out=np.zeros_like(eff), where=total > 0)
    cum = np.cumsum(eff, axis=1)
    start = cum - eff
    ex = np.clip(cum - np.maximum(start, free), 0.0, None) * mask
    ex_total = ex.sum(axis=1, keepdims=True)
    causation = np.divide(ex, ex_total, out=np.zeros_like(ex), where=ex_total > 0)
    causation = np.where(ex_total > 0, causation, pro_rata)
    if rule == "postage_stamp":
        return pro_rata
    if rule == "participant_funded":
        return causation
    if rule == "hybrid":
        from ..shared.cost_model import HYBRID_DIRECT_SHARE

        return HYBRID_DIRECT_SHARE * causation + (1 - HYBRID_DIRECT_SHARE) * pro_rata
    raise ValueError(f"unknown rule {rule!r}")


def simulate_group(
    group: StudyGroup,
    p_withdraw: float,
    sampler: hazard.TenureSampler,
    cfg: CascadeConfig,
    params: CostParams = DEFAULT_PARAMS,
) -> dict | None:
    """Monte Carlo one study group. Returns None if it never triggers an upgrade."""
    mw = group.mw
    k = mw.size
    if k < cfg.min_group_size or group.need_mw <= 0:
        return None

    rng = _group_rng(cfg.seed, group.key)
    n = cfg.n_draws
    if cfg.withdrawal_correlation > 0:
        # Gaussian copula: one latent shock per study group plus idiosyncratic
        # noise per member. Marginals are unchanged, so the withdrawal rate is
        # the same measured rate; only the co-occurrence changes.
        from scipy.stats import norm

        rho = float(cfg.withdrawal_correlation)
        common = rng.standard_normal((n, 1))
        idio = rng.standard_normal((n, k))
        latent = np.sqrt(rho) * common + np.sqrt(1.0 - rho) * idio
        withdrew = norm.cdf(latent) < p_withdraw
    else:
        withdrew = rng.random((n, k)) < p_withdraw
    tenure = sampler.sample(n * k, rng).reshape(n, k)

    in_scope = ~(withdrew & (tenure <= cfg.scope_day))
    survivor = ~withdrew
    free = group.free_headroom_mw
    factor = locus_cost_factor(group.locus, params)
    exponent = cfg.exponent_override if cfg.exponent_override is not None else params.exponent

    def cost_of(need: np.ndarray) -> np.ndarray:
        need = np.clip(need, 0.0, None)
        raw = params.fixed_usd + params.scale_usd * np.power(need, exponent)
        return np.where(need > 0, raw * factor, 0.0)

    need0 = np.clip((mw[None, :] * in_scope).sum(axis=1) - free, 0.0, None)
    cost0 = cost_of(need0)
    initial = cost0[:, None] * _shares(mw, in_scope, free, cfg.rule)

    need1 = np.clip((mw[None, :] * survivor).sum(axis=1) - free, 0.0, None)
    cost1 = cost_of(need1)

    final = {
        "sunk_stays": initial * survivor,
        "restudy": cost1[:, None] * _shares(mw, survivor, free, cfg.rule),
        "follows_upgrade": cost0[:, None] * _shares(mw, survivor, free, cfg.rule),
    }

    base = (initial * survivor).sum(axis=1)
    valid = base > 0
    out = {
        "group_key": group.key,
        "locus": group.locus,
        "region": group.region,
        "q_year": group.q_year,
        "size": k,
        "group_mw": float(mw.sum()),
        "free_headroom_mw": free,
        "initial_cost_usd": float(cost0.mean()),
        "survivor_mw_share": float((mw[None, :] * survivor).sum(axis=1).mean() / mw.sum()),
        "post_scope_withdrawal_share": float((withdrew & (tenure > cfg.scope_day)).mean()),
        "n_valid_draws": int(valid.sum()),
    }
    for name in cfg.treatments:
        paid = (final[name] * survivor).sum(axis=1)
        ratio = np.divide(paid, base, out=np.ones_like(paid), where=valid)
        out[f"inflation_{name}"] = float(ratio[valid].mean()) if valid.any() else np.nan
        out[f"survivor_paid_{name}_usd"] = float(paid.mean())
    out["initial_survivor_usd"] = float(base.mean())
    out["stranded_usd"] = float((cost0 - (final["sunk_stays"] * survivor).sum(axis=1)).mean())
    return out


def simulate(
    df: pd.DataFrame, cfg: CascadeConfig | None = None, params: CostParams = DEFAULT_PARAMS
) -> pd.DataFrame:
    """Run the cascade over every study group in `df`."""
    cfg = cfg or CascadeConfig()
    work = df if cfg.regions is None else df[df["region"].isin(cfg.regions)]
    probs = _withdrawal_probabilities(df, cfg)
    samplers, borrowed = hazard.region_tenure_samplers(df, shift=cfg.tenure_shift)
    groups = enumerate_groups(work, method="cluster", group_col=cfg.group_col, params=params)

    rows = []
    for g in groups:
        row = simulate_group(g, probs.get(g.region, 0.75), samplers[g.region], cfg, params)
        if row is not None:
            row["timing_borrowed"] = g.region in borrowed
            row["p_withdraw"] = probs.get(g.region, 0.75)
            rows.append(row)
    return pd.DataFrame(rows)


def headline(groups: pd.DataFrame, treatments: tuple[str, ...] = TREATMENTS) -> dict:
    """Dollar-weighted and typical-group summaries of the cascade."""
    out = {
        "n_groups": int(len(groups)),
        "n_projects_in_groups": int(groups["size"].sum()),
        "mean_group_size": float(groups["size"].mean()),
        "mean_survivor_mw_share": float(groups["survivor_mw_share"].mean()),
        "initial_survivor_usd_total": float(groups["initial_survivor_usd"].sum()),
    }
    for name in treatments:
        paid = groups[f"survivor_paid_{name}_usd"].sum()
        out[f"weighted_inflation_{name}"] = float(paid / groups["initial_survivor_usd"].sum())
        out[f"median_group_inflation_{name}"] = float(groups[f"inflation_{name}"].median())
        out[f"p90_group_inflation_{name}"] = float(groups[f"inflation_{name}"].quantile(0.90))
        out[f"mean_of_ratios_{name}"] = float(groups[f"inflation_{name}"].mean())
    out["stranded_usd_total"] = float(groups["stranded_usd"].sum())
    out["stranded_share_of_initial"] = float(
        groups["stranded_usd"].sum() / groups["initial_cost_usd"].sum()
    )
    return out


def scope_day_sensitivity(
    df: pd.DataFrame,
    cfg: "CascadeConfig | None" = None,
    params: CostParams = DEFAULT_PARAMS,
    days: tuple[float, ...] = (365.0, 547.0, 792.0, 1100.0),
) -> pd.DataFrame:
    """The headline across the whole defensible scoping window.

    Later scoping means more projects leave before the upgrade is written down,
    so the cascade shrinks. This is the assumption the headline is most
    sensitive to, which is why it is reported in track 2 itself rather than
    left for the falsification harness.
    """
    cfg = cfg or CascadeConfig()
    rows = []
    for day in days:
        head = headline(simulate(df, replace(cfg, scope_day=float(day)), params))
        rows.append(
            {
                "scope_day": float(day),
                "weighted_inflation_follows_upgrade": head["weighted_inflation_follows_upgrade"],
                "weighted_inflation_restudy": head["weighted_inflation_restudy"],
                "stranded_share_of_initial": head["stranded_share_of_initial"],
            }
        )
    return pd.DataFrame(rows)


def seed_uncertainty(
    df: pd.DataFrame,
    cfg: "CascadeConfig | None" = None,
    params: CostParams = DEFAULT_PARAMS,
    seeds: tuple[int, ...] = (20260904, 11, 202, 3003, 40004),
) -> dict:
    """Monte Carlo spread of the headline across independent seeds.

    A headline quoted without this is a headline whose precision nobody has
    checked. Reported as the range across seeds, not a parametric interval,
    because the draws are not independent across groups within a seed.
    """
    cfg = cfg or CascadeConfig()
    values = [
        headline(simulate(df, replace(cfg, seed=seed), params))[
            "weighted_inflation_follows_upgrade"
        ]
        for seed in seeds
    ]
    arr = np.array(values, dtype=float)
    return {
        "n_seeds": len(seeds),
        "n_draws_each": cfg.n_draws,
        "mean": float(arr.mean()),
        "min": float(arr.min()),
        "max": float(arr.max()),
        "std": float(arr.std(ddof=1)),
        "spread_share_of_mean": float((arr.max() - arr.min()) / arr.mean()),
    }


def dollar_coverage(
    df: pd.DataFrame,
    cfg: "CascadeConfig | None" = None,
    params: CostParams = DEFAULT_PARAMS,
) -> dict:
    """What share of the system's upgrade cost the cascade headline speaks for.

    A study group of one has no cascade by construction: nobody is left behind
    to inherit anything. The headline therefore describes the multi-member
    groups only, and this is how much of the money that is. Quoting the
    headline without it would imply the whole queue is exposed.
    """
    cfg = cfg or CascadeConfig()
    groups = enumerate_groups(df, method="cluster", group_col=cfg.group_col, params=params)
    from ..shared.costgen import upgrade_cost_usd

    total = multi = 0.0
    n_total = n_multi = 0
    for g in groups:
        if g.need_mw <= 0:
            continue
        cost = upgrade_cost_usd(g.need_mw, g.locus, params)
        total += cost
        n_total += 1
        if g.size >= cfg.min_group_size:
            multi += cost
            n_multi += 1
    return {
        "n_groups_with_upgrades": n_total,
        "n_multi_member_groups": n_multi,
        "share_of_groups_multi_member": float(n_multi / n_total) if n_total else 0.0,
        "share_of_upgrade_dollars_multi_member": float(multi / total) if total else 0.0,
    }


def _weighted(g: pd.DataFrame, treatment: str) -> float:
    """Dollar-weighted inflation: total paid by survivors over total initially assigned.

    The mean of per-group ratios is NOT used as a headline anywhere in this
    repo. Groups whose survivors held a sliver of the initial cost produce
    ratios in the hundreds, and averaging ratios lets those groups, which
    carry almost no dollars, set the number. Track 8 documents the size of
    that gap.
    """
    base = g["initial_survivor_usd"].sum()
    return float(g[f"survivor_paid_{treatment}_usd"].sum() / base) if base > 0 else float("nan")


def by_queue_depth(groups: pd.DataFrame, treatment: str = "follows_upgrade") -> pd.DataFrame:
    """Cascade size as a function of how many projects share the upgrade."""
    bins = [2, 3, 5, 10, 20, 10**9]
    labels = ["2", "3-4", "5-9", "10-19", "20+"]
    g = groups.copy()
    g["depth"] = pd.cut(g["size"], bins=bins, labels=labels, right=False)
    rows = []
    for depth, block in g.groupby("depth", observed=True):
        rows.append(
            {
                "depth": str(depth),
                "n_groups": int(len(block)),
                "weighted_inflation": _weighted(block, treatment),
                "median_inflation": float(block[f"inflation_{treatment}"].median()),
                "mean_survivor_share": float(block["survivor_mw_share"].mean()),
            }
        )
    return pd.DataFrame(rows)


def by_withdrawal_rate(groups: pd.DataFrame, treatment: str = "follows_upgrade") -> pd.DataFrame:
    """Cascade size as a function of realized survivor capacity share."""
    g = groups.copy()
    edges = [0.0, 0.15, 0.25, 0.35, 0.45, 0.6, 1.01]
    g["surv_bin"] = pd.cut(g["survivor_mw_share"], bins=edges, right=False)
    rows = []
    for b, block in g.groupby("surv_bin", observed=True):
        rows.append(
            {
                "survivor_mw_share_bin": str(b),
                "bin_mid": float((b.left + b.right) / 2),
                "n_groups": int(len(block)),
                "weighted_inflation": _weighted(block, treatment),
                "median_inflation": float(block[f"inflation_{treatment}"].median()),
                "mean_size": float(block["size"].mean()),
            }
        )
    return pd.DataFrame(rows)


def by_region(groups: pd.DataFrame, treatments: tuple[str, ...] = TREATMENTS) -> pd.DataFrame:
    """Per-region cascade summary; track 6 lives on this."""
    rows = []
    for region, block in groups.groupby("region"):
        row = {
            "region": str(region),
            "n_groups": int(len(block)),
            "p_withdraw": float(block["p_withdraw"].iloc[0]),
            "timing_borrowed": bool(block["timing_borrowed"].iloc[0]),
            "mean_group_size": float(block["size"].mean()),
            "mean_survivor_mw_share": float(block["survivor_mw_share"].mean()),
            "stranded_share_of_initial": float(
                block["stranded_usd"].sum() / block["initial_cost_usd"].sum()
            ),
        }
        for t in treatments:
            row[f"weighted_inflation_{t}"] = _weighted(block, t)
            row[f"median_inflation_{t}"] = float(block[f"inflation_{t}"].median())
        rows.append(row)
    return pd.DataFrame(rows).sort_values("weighted_inflation_follows_upgrade", ascending=False)
