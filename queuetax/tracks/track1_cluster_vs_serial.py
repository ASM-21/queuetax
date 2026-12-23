"""Track 1 -- cluster vs serial study cost variance.

Question: does group/cluster study methodology change the network upgrade cost
a project is assigned, relative to serial first-come-first-served study, for
otherwise identical queue positions?

This is the mechanical claim underneath every cluster-study reform: that
grouping saves money system-wide even if individual projects sometimes pay
more. Both halves of that sentence are testable here, and they need different
tests. System-wide saving is a comparison of two totals. "Individual projects
sometimes pay more" is a WITHIN-PROJECT question, so the test is paired: the
same project, the same locus, the same queue position, studied two ways.

The cluster window is an arbitrary modeling choice, which is a real weakness.
Two things are done about it rather than one. First, the default window (12
months) is stated, not derived. Second, the entities that publish their own
cluster labels (CAISO, MISO, SPP mostly) let the same comparison run on REAL
cluster membership, so the simulated window can be checked against the thing
it stands in for. Track 8 additionally re-runs the whole track at 24 months.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

from ..shared.cost_model import RULES, run_study
from ..shared.costgen import DEFAULT_PARAMS, CostParams
from ..shared.schema import as_text


def paired_frame(
    df: pd.DataFrame,
    rule: str = "postage_stamp",
    group_col: str = "cluster_key",
    params: CostParams = DEFAULT_PARAMS,
) -> pd.DataFrame:
    """One row per project: network cost under serial study and under cluster study."""
    serial = run_study(df, method="serial", rule="participant_funded", params=params)
    cluster = run_study(df, method="cluster", rule=rule, group_col=group_col, params=params)
    s = serial.assignments[["project_id", "network_cost_usd", "mw", "technology", "region",
                            "locus", "q_year", "group_key"]]
    c = cluster.assignments[["project_id", "network_cost_usd", "group_key"]]
    out = s.merge(c, on="project_id", suffixes=("_serial", "_cluster"), validate="one_to_one")
    out["delta_usd"] = out["network_cost_usd_cluster"] - out["network_cost_usd_serial"]
    out["serial_per_kw"] = out["network_cost_usd_serial"] / (out["mw"] * 1000.0)
    out["cluster_per_kw"] = out["network_cost_usd_cluster"] / (out["mw"] * 1000.0)
    out["delta_per_kw"] = out["cluster_per_kw"] - out["serial_per_kw"]
    out.attrs["total_serial_usd"] = serial.total_upgrade_usd
    out.attrs["total_cluster_usd"] = cluster.total_upgrade_usd
    out.attrs["n_upgrades_serial"] = int(len(serial.upgrades))
    out.attrs["n_upgrades_cluster"] = int(len(cluster.upgrades))
    return out


def paired_test(paired: pd.DataFrame) -> dict:
    """Wilcoxon signed-rank on the within-project cost change.

    Paired, and non-parametric because the cost distribution is lognormal-ish
    with a long right tail: a paired t-test on levels would be driven by a
    handful of transformer-sized differences. Projects whose cost is unchanged
    (zero under both methods) are dropped by the test itself, so the reported
    n is the number of projects the methodology actually moves.
    """
    delta = paired["delta_usd"].to_numpy(float)
    moved = delta[delta != 0]
    stat, p = stats.wilcoxon(moved, alternative="two-sided") if moved.size else (np.nan, np.nan)
    return {
        "n_projects": int(len(paired)),
        "n_moved": int(moved.size),
        "share_pays_more_under_cluster": float((delta > 0).mean()),
        "share_pays_less_under_cluster": float((delta < 0).mean()),
        "share_unchanged": float((delta == 0).mean()),
        "median_delta_usd": float(np.median(delta)),
        "median_delta_usd_moved": float(np.median(moved)) if moved.size else np.nan,
        "mean_delta_usd": float(delta.mean()),
        "wilcoxon_stat": float(stat),
        "wilcoxon_p": float(p),
    }


def distribution_shift(paired: pd.DataFrame) -> pd.DataFrame:
    """Quantiles of assigned cost per kW under each methodology.

    The point of the figure this feeds: the two distributions have similar
    totals and completely different shapes.
    """
    qs = [0.10, 0.25, 0.50, 0.75, 0.90, 0.95, 0.99]
    rows = []
    for name, col in (("serial", "serial_per_kw"), ("cluster", "cluster_per_kw")):
        v = paired[col]
        row = {"method": name, "mean": float(v.mean()), "share_zero": float((v == 0).mean())}
        row.update({f"p{int(q*100)}": float(v.quantile(q)) for q in qs})
        rows.append(row)
    return pd.DataFrame(rows)


def system_totals(paired: pd.DataFrame) -> dict:
    """Total upgrade spend and upgrade count under each methodology."""
    ts, tc = paired.attrs["total_serial_usd"], paired.attrs["total_cluster_usd"]
    return {
        "total_serial_usd": float(ts),
        "total_cluster_usd": float(tc),
        "cluster_saving_share": float((ts - tc) / ts),
        "n_upgrades_serial": paired.attrs["n_upgrades_serial"],
        "n_upgrades_cluster": paired.attrs["n_upgrades_cluster"],
    }


def rule_comparison(
    df: pd.DataFrame, params: CostParams = DEFAULT_PARAMS
) -> pd.DataFrame:
    """Cluster study under each allocation rule, against the serial baseline."""
    rows = []
    for rule in RULES:
        paired = paired_frame(df, rule=rule, params=params)
        t = paired_test(paired)
        t["rule"] = rule
        t.update(system_totals(paired))
        rows.append(t)
    return pd.DataFrame(rows)


def real_cluster_check(
    df: pd.DataFrame, rule: str = "postage_stamp", params: CostParams = DEFAULT_PARAMS
) -> dict:
    """Re-run the paired comparison on entities that publish real cluster labels.

    Projects in those entities without a published label keep their simulated
    window key, so the comparison is "as much real grouping as exists" rather
    than a silently different population. If the simulated window and the real
    cluster give opposite directions, the window is not a fair stand-in and the
    headline should not be stated for entities that use real clusters.
    """
    have = df[df["real_cluster_key"].notna()].copy()
    if have.empty:
        return {"available": False}
    entities = sorted(have["entity"].unique())
    sub = df[df["entity"].isin(entities)].copy()
    sub["mixed_cluster_key"] = as_text(sub["real_cluster_key"].fillna(sub["cluster_key"]))

    window = paired_test(paired_frame(sub, rule=rule, group_col="cluster_key", params=params))
    real = paired_test(paired_frame(sub, rule=rule, group_col="mixed_cluster_key", params=params))
    return {
        "available": True,
        "entities": entities,
        "n_projects": int(len(sub)),
        "share_with_real_label": float(sub["real_cluster_key"].notna().mean()),
        "window": window,
        "real": real,
        "same_direction": bool(
            np.sign(window["median_delta_usd_moved"]) == np.sign(real["median_delta_usd_moved"])
        ),
        "share_more_gap": float(
            real["share_pays_more_under_cluster"] - window["share_pays_more_under_cluster"]
        ),
    }


def run(df: pd.DataFrame, params: CostParams = DEFAULT_PARAMS) -> dict:
    """Everything track 1 reports."""
    paired = paired_frame(df, rule="postage_stamp", params=params)
    out = {
        "paired_test_postage_stamp": paired_test(paired),
        "system_totals": system_totals(paired),
        "distribution_shift": distribution_shift(paired).to_dict("records"),
        "by_rule": rule_comparison(df, params=params).to_dict("records"),
        "real_cluster_check": real_cluster_check(df, params=params),
    }
    return out
