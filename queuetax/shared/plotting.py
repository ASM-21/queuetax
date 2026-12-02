"""Figures. One house style, no seaborn, no per-figure styling drift."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.ticker  # noqa: E402,F401
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

FIG_DIR = Path(__file__).resolve().parents[2] / "figures"
INK = "#1b1b1b"
ACCENT = "#c0392b"
SECOND = "#2b6ca3"
MUTED = "#9aa0a6"


def _style(ax, title: str, xlabel: str, ylabel: str) -> None:
    ax.set_title(title, fontsize=11, color=INK, loc="left")
    ax.set_xlabel(xlabel, fontsize=9)
    ax.set_ylabel(ylabel, fontsize=9)
    ax.tick_params(labelsize=8)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.grid(alpha=0.25, linewidth=0.6)


def _save(fig, name: str) -> Path:
    FIG_DIR.mkdir(exist_ok=True)
    path = FIG_DIR / name
    fig.savefig(path, dpi=160, bbox_inches="tight")
    plt.close(fig)
    return path


def fig_track1_distribution(paired: pd.DataFrame) -> Path:
    """The whole point of track 1: same total-ish, completely different shape."""
    fig, axes = plt.subplots(1, 2, figsize=(10, 4))
    bins = np.logspace(0, 4.5, 60)
    for col, label, color in (
        ("serial_per_kw", "serial study", ACCENT),
        ("cluster_per_kw", "cluster study", SECOND),
    ):
        v = paired[col]
        axes[0].hist(v[v > 0], bins=bins, histtype="step", linewidth=1.6, label=label, color=color)
    axes[0].set_xscale("log")
    _style(
        axes[0],
        "Assigned network upgrade cost per project",
        "$/kW assigned (log scale)",
        "projects",
    )
    axes[0].legend(fontsize=8, frameon=False)

    delta = paired["delta_usd"] / 1e6
    trimmed = delta.clip(delta.quantile(0.01), delta.quantile(0.99))
    axes[1].hist(trimmed, bins=60, color=MUTED, edgecolor="none")
    axes[1].axvline(0, color=INK, linewidth=1)
    axes[1].axvline(delta.median(), color=ACCENT, linewidth=1.4, label="median")
    _style(
        axes[1],
        "Within-project change, cluster minus serial (1st-99th pct)",
        "$ millions",
        "projects",
    )
    axes[1].legend(fontsize=8, frameon=False)
    return _save(fig, "fig1_track1_cost_distribution.png")


def fig_track2_cascade(by_surv: pd.DataFrame, by_depth: pd.DataFrame) -> Path:
    """Social preview: the cost inflation curve."""
    fig, axes = plt.subplots(1, 2, figsize=(10, 4))
    axes[0].plot(
        by_surv["bin_mid"], by_surv["weighted_inflation"], "o-", color=ACCENT, linewidth=2
    )
    axes[0].axhline(1.0, color=INK, linewidth=1, linestyle="--")
    _style(
        axes[0],
        "Survivors pay more the more of their group leaves",
        "share of group capacity that survives",
        "cost inflation for survivors (x)",
    )
    axes[1].bar(
        by_depth["depth"], by_depth["weighted_inflation"], color=SECOND, width=0.6
    )
    axes[1].axhline(1.0, color=INK, linewidth=1, linestyle="--")
    _style(
        axes[1],
        "and the more projects shared the upgrade",
        "projects in the study group",
        "cost inflation for survivors (x)",
    )
    return _save(fig, "fig2_track2_cascade.png")


def fig_track4_technology(by_tech: pd.DataFrame) -> Path:
    fig, ax = plt.subplots(figsize=(7, 4))
    d = by_tech.sort_values("mean_swing_usd_per_kw")
    colors = [ACCENT if v > 0 else SECOND for v in d["mean_swing_usd_per_kw"]]
    ax.barh(d["technology"], d["mean_swing_usd_per_kw"], color=colors)
    ax.axvline(0, color=INK, linewidth=1)
    _style(
        ax,
        "Effect of moving from serial participant funding to cluster postage stamping",
        "change in assigned cost, $/kW (negative = cheaper under clusters)",
        "",
    )
    return _save(fig, "fig3_track4_technology.png")


def fig_track6_regional(table: pd.DataFrame) -> Path:
    fig, ax = plt.subplots(figsize=(7.5, 4.2))
    d = table.sort_values("weighted_inflation_follows_upgrade")
    colors = [MUTED if b else ACCENT for b in d["timing_borrowed"]]
    ax.barh(d["region"], d["weighted_inflation_follows_upgrade"], color=colors)
    ax.axvline(1.0, color=INK, linewidth=1, linestyle="--")
    _style(
        ax,
        "Cascade by region (grey = withdrawal timing borrowed, not reported)",
        "cost inflation for survivors (x)",
        "",
    )
    return _save(fig, "fig4_track6_regional.png")


def fig_track3_readiness(results: dict) -> Path:
    fig, ax = plt.subplots(figsize=(7, 4))
    labels = ["first-come\n(baseline)", "first-ready\n(readiness signal)", "first-ready\n(null signal)"]
    values = [
        results["real_signal"]["fcfs_early_cycle_waste_share"],
        results["real_signal"]["frfs_early_cycle_waste_share"],
        results["noise_signal"]["frfs_early_cycle_waste_share"],
    ]
    ax.bar(labels, values, color=[MUTED, SECOND, ACCENT], width=0.55)
    for i, v in enumerate(values):
        ax.text(i, v + 0.005, f"{v:.1%}", ha="center", fontsize=9)
    _style(
        ax,
        "Early study capacity spent on projects that never interconnect",
        "",
        "share of admitted projects",
    )
    return _save(fig, "fig5_track3_readiness.png")


def fig_track5_hazard(cox: dict) -> Path:
    fig, ax = plt.subplots(figsize=(7, 4.5))
    hr = pd.Series(cox["hazard_ratios"]).sort_values()
    labels = [k.replace("technology_", "tech: ").replace("region_", "region: ") for k in hr.index]
    ax.barh(labels, hr.values, color=[ACCENT if v > 1 else SECOND for v in hr.values])
    ax.axvline(1.0, color=INK, linewidth=1, linestyle="--")
    _style(
        ax,
        "Withdrawal hazard ratios from real queue tenure (no modeled dollars)",
        "hazard ratio (>1 = withdraws sooner)",
        "",
    )
    return _save(fig, "fig6_track5_hazard.png")


def fig_track9_utility(payload: dict) -> Path:
    """Utility exposure against the spread that random labels alone produce."""
    table = pd.DataFrame(payload["table"]).sort_values("weighted_inflation")
    null = payload["permutation_null"]
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.4), width_ratios=[2, 1])

    values = table["weighted_inflation"].to_numpy(float)
    ex = payload.get("worked_example", {})
    colors = [ACCENT if (u, r) == (ex.get("utility"), ex.get("region")) else MUTED
              for u, r in zip(table["utility"], table["region"])]
    axes[0].bar(range(len(values)), values, color=colors, width=0.9)
    axes[0].axhline(np.median(values), color=SECOND, linewidth=1.2, linestyle="--",
                    label="median utility")
    _style(
        axes[0],
        f"Exposure by transmission owner ({len(values)} utilities, 20+ study groups each)",
        "utilities, sorted",
        "cost inflation for survivors (x)",
    )
    axes[0].set_xticks([])
    axes[0].legend(fontsize=8, frameon=False)

    axes[1].bar(
        ["observed", "random\nlabels"],
        [null["observed_std"], null["null_std_mean"]],
        color=[ACCENT, MUTED], width=0.55,
    )
    axes[1].errorbar(
        [1], [null["null_std_mean"]],
        yerr=[[0], [null["null_std_p95"] - null["null_std_mean"]]],
        color=INK, capsize=4, linewidth=1,
    )
    _style(axes[1], "Most of that spread is slicing noise", "", "spread across utilities (sd)")
    return _save(fig, "fig7_track9_utility.png")


def fig_track10_penalty(payload: dict) -> Path:
    """Penalty coverage, with the earlier assumption shown beside the correction."""
    sens = payload["sensitivities"]
    signed = payload["signed_share_measurement"]["share"]
    labels = [
        "all leave in\nrestudy (5%)",
        f"Order 2023\nas written\n({signed:.0%} had signed)",
        "earlier assumption:\nevery late leaver\nhad signed",
        "all leave after\nsigning (20%)",
        "if the upgrade is\nalready committed",
    ]
    values = [
        sens["all_at_lowest_tier"]["coverage_ratio"],
        payload["headline"]["coverage_ratio"],
        sens["every_long_tenure_withdrawal_signed"]["coverage_ratio"],
        sens["all_at_top_tier"]["coverage_ratio"],
        sens["committed_upgrade_treatment"]["coverage_ratio"],
    ]
    colors = [MUTED, SECOND, MUTED, MUTED, ACCENT]

    fig, ax = plt.subplots(figsize=(9.5, 4.6))
    bars = ax.bar(labels, values, color=colors, width=0.6)
    bars[2].set_hatch("//")
    bars[2].set_edgecolor(INK)
    ax.axhline(1.0, color=INK, linewidth=1.2, linestyle="--")
    ax.text(4.48, 1.02, "fully covered", fontsize=8, color=INK, ha="right")
    for bar, value in zip(bars, values):
        ax.text(bar.get_x() + bar.get_width() / 2, value + 0.02, f"{value:.0%}",
                ha="center", fontsize=9)
    ax.set_ylim(0, 1.15)
    ax.tick_params(axis="x", labelsize=7.5)
    _style(
        ax,
        "Withdrawal penalties collected against the cost shifted onto projects that stayed",
        "",
        "share of the cost shift covered",
    )
    return _save(fig, "fig8_track10_penalty.png")


def fig_track2_bursts(payload: dict) -> Path:
    """Real withdrawals come in bursts; calibrated bursts widen the cascade's
    spread without lifting its upper tail."""
    calib = payload["calibration"]
    rows = sorted(calib["by_region"], key=lambda r: r["real"], reverse=True)
    fig, (left, right) = plt.subplots(1, 2, figsize=(11.5, 4.8))

    y = np.arange(len(rows))
    pooled = calib["pooled_omega"]
    # The share each region actually runs at in the experiment: its own fit,
    # or the pooled median where its timing is not measured.
    used = [r["omega"] if r["calibrated"] else pooled for r in rows]
    real = [r["real"] for r in rows]
    indep = [r["independent"] for r in rows]
    modeled = [float(np.interp(w, calib["grid"], r["curve"])) for w, r in zip(used, rows)]
    left.scatter(indep, y, color=MUTED, s=28, label="independent timing (headline model)", zorder=3)
    left.scatter(modeled, y, color=SECOND, s=28, marker="s",
                 label="burst share used in the experiment", zorder=3)
    left.scatter(real, y, color=ACCENT, s=34, marker="D", label="real withdrawal dates", zorder=4)
    left.set_yticks(y)
    left.set_yticklabels([
        f"{r['region']}  (fitted {r['omega']:.2f})" if r["calibrated"]
        else f"{r['region']}*  (pooled {pooled:.2f})"
        for r in rows
    ], fontsize=8)
    left.invert_yaxis()
    left.set_xscale("log")
    ticks = [1, 2, 5, 10, 20, 50, 100, 200]
    left.set_xticks(ticks)
    left.set_xticklabels([str(t) for t in ticks])
    left.xaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())
    left.legend(fontsize=7.5, loc="lower right", frameon=False)
    _style(left, "Monthly withdrawal dispersion (variance / mean)", "dispersion index, log scale", "")
    left.text(0.0, -0.16, "* under half of withdrawals dated: not used to fit, run at the pooled share",
              transform=left.transAxes, fontsize=7, color=MUTED)

    ind = payload["variants"]["independent"]["by_region"]
    bur = payload["variants"]["bursts"]["by_region"]
    regions = sorted(ind, key=lambda r: ind[r]["p50"])
    yy = np.arange(len(regions))
    for i, region in enumerate(regions):
        a, b = ind[region], bur[region]
        right.plot([a["p05"], a["p95"]], [i - 0.13, i - 0.13], color=MUTED, linewidth=4,
                   solid_capstyle="butt")
        right.plot([b["p05"], b["p95"]], [i + 0.13, i + 0.13], color=SECOND, linewidth=4,
                   solid_capstyle="butt")
        right.plot([b["p95"]], [i + 0.13], marker="|", color=INK, markersize=9)
    right.plot([], [], color=MUTED, linewidth=4, label="independent timing")
    right.plot([], [], color=SECOND, linewidth=4, label="fitted bursts")
    right.set_yticks(yy)
    right.set_yticklabels(regions, fontsize=8)
    right.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    right.legend(fontsize=7.5, loc="lower right", frameon=False)
    _style(right, "Region's stranded share, 5th to 95th percentile of draws",
           "share of initially allocated upgrade cost stranded", "")
    fig.tight_layout()
    return _save(fig, "fig9_track2_bursts.png")
