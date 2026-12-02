"""Track 9 -- utility-level exposure, and whether the region is the right unit.

Question: cost allocation rules are set at the balancing authority level, and
track 6 reports the cascade by region. But an upgrade is triggered on one
transmission owner's system. Does exposure vary more between utilities inside a
region than it does between regions?

If it does, the regional framing everyone uses, including track 6 of this repo,
is coarser than the thing it describes, and a utility-level view is not a
convenience feature but the correct resolution.

The trap here is obvious once stated: cut any population finely enough and the
slices will differ, because small slices are noisy. So the spread across
utilities is compared against a permutation null that shuffles utility labels
within each region, keeping the region, the group sizes and the number of
utilities intact and destroying only the association between a utility and its
own study groups. Spread that survives that shuffle is real; spread that does
not is arithmetic.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from ..shared.costgen import DEFAULT_PARAMS, CostParams
from . import track2_cascade as t2

#: A utility needs this many study groups before its exposure is reported.
MIN_GROUPS = 20


def attach_utility(
    groups: pd.DataFrame, df: pd.DataFrame, min_agreement: float = 0.5
) -> pd.DataFrame:
    """Label each study group with the local transmission owner.

    A study area is a transmission provider plus a county, and the local
    utility is a property of the county, so the modal utility among the
    projects at that locus is the right label. Two rules keep the labels from
    being wishful:

    - loci where no utility is reported are dropped, not pooled into an
      "unknown" bucket that would then be compared against real utilities
    - loci where the modal owner holds less than `min_agreement` of the
      reported labels are dropped too, since a county split between two owners
      cannot be attributed to either
    """
    known = df[df["utility"].notna() & (df["utility"] != "nan")]
    if known.empty:
        return groups.iloc[0:0].assign(utility=pd.Series(dtype=object))
    counts = known.groupby(["locus", "utility"]).size().rename("n").reset_index()
    totals = counts.groupby("locus")["n"].transform("sum")
    counts["agreement"] = counts["n"] / totals
    # Ties broken by name so the label is deterministic across runs.
    best = counts.sort_values(["locus", "n", "utility"]).groupby("locus").tail(1)
    best = best[best["agreement"] >= min_agreement][["locus", "utility", "agreement"]]
    out = groups.merge(best, on="locus", how="inner")
    return out.copy()


def utility_table(
    groups: pd.DataFrame, min_groups: int = MIN_GROUPS, treatment: str = "follows_upgrade"
) -> pd.DataFrame:
    """Dollar-weighted exposure for every utility with enough study groups."""
    rows = []
    for (region, utility), block in groups.groupby(["region", "utility"]):
        if len(block) < min_groups:
            continue
        base = block["initial_survivor_usd"].sum()
        if base <= 0:
            continue
        rows.append(
            {
                "region": str(region),
                "utility": str(utility),
                "n_groups": int(len(block)),
                "n_projects": int(block["size"].sum()),
                "mean_group_size": float(block["size"].mean()),
                "mean_survivor_mw_share": float(block["survivor_mw_share"].mean()),
                "weighted_inflation": float(
                    block[f"survivor_paid_{treatment}_usd"].sum() / base
                ),
                "stranded_share_of_initial": float(
                    block["stranded_usd"].sum() / block["initial_cost_usd"].sum()
                ),
            }
        )
    return pd.DataFrame(rows).sort_values("weighted_inflation", ascending=False)


def _spread(values: np.ndarray) -> dict:
    return {
        "n": int(values.size),
        "min": float(values.min()),
        "max": float(values.max()),
        "ratio_max_over_min": float(values.max() / values.min()),
        "iqr": float(np.percentile(values, 75) - np.percentile(values, 25)),
        "std": float(values.std(ddof=1)) if values.size > 1 else 0.0,
    }


def permutation_null(
    groups: pd.DataFrame,
    table: pd.DataFrame,
    n_permutations: int = 200,
    seed: int = 20260904,
    treatment: str = "follows_upgrade",
    min_groups: int = MIN_GROUPS,
) -> dict:
    """How much utility-level spread appears when the labels mean nothing.

    Utility labels are shuffled WITHIN each region, so every permutation keeps
    the regional composition and the number of groups per utility and destroys
    only which groups belong to which utility.
    """
    rng = np.random.default_rng(seed)
    observed = _spread(table["weighted_inflation"].to_numpy(float))
    stats = []
    work = groups.copy()
    for _ in range(n_permutations):
        shuffled = work.copy()
        shuffled["utility"] = (
            work.groupby("region")["utility"]
            .transform(lambda s: rng.permutation(s.to_numpy()))
        )
        perm_table = utility_table(shuffled, min_groups=min_groups, treatment=treatment)
        if len(perm_table) < 2:
            continue
        spread = _spread(perm_table["weighted_inflation"].to_numpy(float))
        spread["between_region_share"] = variance_decomposition(perm_table)[
            "between_region_share"
        ]
        stats.append(spread)
    null_std = np.array([s["std"] for s in stats])
    null_ratio = np.array([s["ratio_max_over_min"] for s in stats])
    null_between = np.array([s["between_region_share"] for s in stats])
    return {
        "n_permutations": int(null_std.size),
        "observed_std": observed["std"],
        "null_std_mean": float(null_std.mean()),
        "null_std_p95": float(np.percentile(null_std, 95)),
        "observed_ratio_max_over_min": observed["ratio_max_over_min"],
        "null_ratio_mean": float(null_ratio.mean()),
        "null_ratio_p95": float(np.percentile(null_ratio, 95)),
        "p_value_std": float((null_std >= observed["std"]).mean()),
        "p_value_ratio": float((null_ratio >= observed["ratio_max_over_min"]).mean()),
        "null_between_region_share_mean": float(null_between.mean()),
        # Apparent spread is real structure plus slicing noise. The null
        # measures the noise, so subtracting in variance leaves the part that
        # belongs to utilities actually differing.
        "real_component_std": float(
            np.sqrt(max(observed["std"] ** 2 - float(null_std.mean()) ** 2, 0.0))
        ),
        "share_of_variance_real": float(
            max(observed["std"] ** 2 - float(null_std.mean()) ** 2, 0.0)
            / observed["std"] ** 2
        ),
        "exceeds_null": bool(observed["std"] > np.percentile(null_std, 95)),
        "ratio_exceeds_null": bool(
            observed["ratio_max_over_min"] > np.percentile(null_ratio, 95)
        ),
        "reading": (
            "Shuffling utility labels within a region keeps the region, the "
            "number of utilities and each utility's group count, and destroys "
            "only which groups belong to which utility. Spread that the shuffle "
            "reproduces is a property of slicing a population finely, not of "
            "utilities differing."
        ),
    }


def variance_decomposition(table: pd.DataFrame) -> dict:
    """How much of the variation in utility exposure is between regions?

    A one-way decomposition of utility-level exposure on region. A small
    between-region share means the regional label explains little of what a
    given utility faces, which is the claim this track is testing.
    """
    values = table["weighted_inflation"].to_numpy(float)
    grand = values.mean()
    between = 0.0
    for _, block in table.groupby("region"):
        v = block["weighted_inflation"].to_numpy(float)
        between += v.size * (v.mean() - grand) ** 2
    total = float(((values - grand) ** 2).sum())
    return {
        "between_region_share": float(between / total) if total > 0 else np.nan,
        "within_region_share": float(1 - between / total) if total > 0 else np.nan,
        "n_utilities": int(len(table)),
        "n_regions": int(table["region"].nunique()),
    }


def compare_to_regional_spread(table: pd.DataFrame, regional_table: pd.DataFrame) -> dict:
    """Utility spread inside one region against the whole cross-region spread."""
    regional = regional_table["weighted_inflation_follows_upgrade"].to_numpy(float)
    out = {"cross_region_ratio_max_over_min": float(regional.max() / regional.min())}
    for region in ("PJM", "MISO", "West"):
        block = table[table["region"] == region]
        if len(block) < 3:
            continue
        s = _spread(block["weighted_inflation"].to_numpy(float))
        out[f"{region.lower()}_utility_spread"] = s
        out[f"{region.lower()}_exceeds_cross_region"] = bool(
            s["ratio_max_over_min"] > out["cross_region_ratio_max_over_min"]
        )
    return out


def example_utility(table: pd.DataFrame, region: str = "PJM") -> str:
    """The worked example is picked by a fixed rule, not by its result: the
    transmission owner with the most study groups in the region, which is also
    the one whose number rests on the most data."""
    block = table[table["region"] == region]
    return str(block.sort_values(["n_groups", "utility"], ascending=[False, True])
               .iloc[0]["utility"])


def worked_example(table: pd.DataFrame, utility: str | None = None,
                   region: str = "PJM") -> dict:
    """One utility's own exposure, in the terms its interconnection team uses.

    Matched on region as well as name: some owners (AEP, for one) report
    in more than one region, and each region is a separate row."""
    if utility is None:
        utility = example_utility(table, region)
    match = table[(table["utility"].str.upper() == utility.upper())
                  & (table["region"] == region)]
    if match.empty:
        return {"available": False, "utility": utility}
    row = match.iloc[0]
    same_region = table[table["region"] == row["region"]].sort_values(
        "weighted_inflation", ascending=False
    ).reset_index(drop=True)
    rank = int(same_region.index[same_region["utility"] == row["utility"]][0]) + 1
    return {
        "available": True,
        "utility": str(row["utility"]),
        "region": str(row["region"]),
        "n_groups": int(row["n_groups"]),
        "n_projects": int(row["n_projects"]),
        "weighted_inflation": float(row["weighted_inflation"]),
        "stranded_share_of_initial": float(row["stranded_share_of_initial"]),
        "mean_survivor_mw_share": float(row["mean_survivor_mw_share"]),
        "rank_in_region": [rank, int(len(same_region))],
        "region_median_inflation": float(same_region["weighted_inflation"].median()),
    }


def run(
    df: pd.DataFrame,
    groups: pd.DataFrame | None = None,
    regional_table: pd.DataFrame | None = None,
    params: CostParams = DEFAULT_PARAMS,
    n_permutations: int = 200,
) -> dict:
    if groups is None:
        groups = t2.simulate(df, t2.CascadeConfig(), params)
    if regional_table is None:
        regional_table = t2.by_region(groups)
    labelled = attach_utility(groups, df)
    table = utility_table(labelled)
    return {
        "min_groups_per_utility": MIN_GROUPS,
        "n_utilities_reported": int(len(table)),
        "n_groups_labelled": int(len(labelled)),
        "share_of_groups_labelled": float(len(labelled) / len(groups)),
        "table": table.to_dict("records"),
        "spread": _spread(table["weighted_inflation"].to_numpy(float)),
        "permutation_null": permutation_null(labelled, table, n_permutations=n_permutations),
        "variance_decomposition": variance_decomposition(table),
        "versus_regional": compare_to_regional_spread(table, regional_table),
        "worked_example": worked_example(table),
    }
