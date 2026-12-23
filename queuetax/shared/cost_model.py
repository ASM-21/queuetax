"""Network upgrade cost allocation engine.

Every track calls this. It answers one question: given a queue position, a
study assignment (serial or cluster), and a cost-causation rule, what dollar
figure lands on each project in the study group?

Model in one paragraph. A locus (a transmission provider plus a county, the
best available proxy for "shares a constraint") starts with some spare
injection capability. Projects consume it in queue order. Once a project or a
group pushes cumulative requested capacity past what is available, an upgrade
is triggered, sized to the shortfall, and priced off an engineering cost curve
with economies of scale. The study methodology decides how the upgrade is
SIZED; the allocation rule decides how it is SPLIT.

    serial   -- each project studied alone, upgrade sized to its own shortfall
                plus a margin, no coordination with what is behind it
    cluster  -- projects in the same window studied together, one jointly
                sized upgrade for the group's aggregate shortfall

    participant_funded -- cost follows causation: a member pays for the MW it
                          personally pushes past the available capacity, so
                          early-in-window members can pay nothing
    postage_stamp      -- cost socialized pro rata by capacity across the group
    hybrid             -- direct-assignment share participant funded, the rest
                          postage stamped (the shared-network-upgrade design)

Under serial study a group has exactly one member, so all three rules give the
same answer. That is a property of the model, not a bug, and it is what makes
the serial-vs-cluster comparison in track 1 a clean paired test.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .costgen import DEFAULT_PARAMS, CostParams, upgrade_cost_usd
from .schema import as_text

RULES = ("participant_funded", "postage_stamp", "hybrid")
METHODS = ("serial", "cluster")

#: Origin for StudyGroup.q_days.
Q_DAY_ORIGIN = pd.Timestamp("2000-01-01")

#: Share of an upgrade treated as directly assignable under the hybrid rule.
HYBRID_DIRECT_SHARE = 0.40


def excess_mw(mw: np.ndarray, free_headroom_mw: float) -> np.ndarray:
    """MW each member contributes above the free headroom, in queue order.

    Members are consumed in the order given. The member that crosses the
    threshold pays for the crossing portion only, not for the whole upgrade,
    which is the difference between cost causation and last-one-in-pays-all.
    """
    mw = np.asarray(mw, dtype=float)
    cum = np.cumsum(mw)
    start = cum - mw
    return np.clip(cum - np.maximum(start, free_headroom_mw), 0.0, None)


def allocate(
    cost_usd: float,
    mw: np.ndarray,
    free_headroom_mw: float,
    rule: str = "postage_stamp",
    hybrid_direct_share: float = HYBRID_DIRECT_SHARE,
) -> np.ndarray:
    """Split one upgrade's cost across the members of a study group."""
    mw = np.asarray(mw, dtype=float)
    if cost_usd <= 0 or mw.size == 0:
        return np.zeros(mw.shape)
    if rule not in RULES:
        raise ValueError(f"unknown allocation rule {rule!r}; expected one of {RULES}")

    ex = excess_mw(mw, free_headroom_mw)
    causation = ex / ex.sum() if ex.sum() > 0 else np.full(mw.shape, 1.0 / mw.size)
    pro_rata = mw / mw.sum()

    if rule == "participant_funded":
        shares = causation
    elif rule == "postage_stamp":
        shares = pro_rata
    else:
        shares = hybrid_direct_share * causation + (1.0 - hybrid_direct_share) * pro_rata
    return cost_usd * shares


@dataclass
class StudyGroup:
    """One study group and the state of its locus when it was studied.

    `free_headroom_mw` is what was left at the locus when this group entered
    study, after every earlier group consumed its share. It is the quantity
    that makes queue position matter: the same project studied at the front of
    a locus pays nothing and studied at the back pays for a transformer.
    """

    key: str
    locus: str
    region: str
    project_ids: list[str]
    mw: np.ndarray
    free_headroom_mw: float
    need_mw: float
    q_year: int
    #: Members' request dates, in days since 2000-01-01. Only the withdrawal
    #: burst model reads them: a shared calendar date lands at a different
    #: tenure for each member depending on when that member applied.
    q_days: np.ndarray | None = None

    @property
    def size(self) -> int:
        return int(self.mw.size)


def enumerate_groups(
    df: pd.DataFrame,
    method: str = "cluster",
    group_col: str = "cluster_key",
    params: CostParams = DEFAULT_PARAMS,
) -> list[StudyGroup]:
    """Walk every locus in queue order and emit its study groups.

    Shared by run_study and by the withdrawal simulations in tracks 2 and 6,
    so the queue sequencing exists in exactly one place.
    """
    if method not in METHODS:
        raise ValueError(f"unknown study method {method!r}")
    work = df.sort_values(["locus", "q_date", "project_id"], kind="mergesort")
    groups: list[StudyGroup] = []

    for locus, block in work.groupby("locus", sort=False):
        capacity = float(block["locus_headroom_mw"].iloc[0])
        committed = 0.0
        if method == "serial":
            members = [(pid, sub) for pid, sub in block.groupby("project_id", sort=False)]
            members.sort(key=lambda kv: (kv[1]["q_date"].iloc[0], kv[0]))
        else:
            keys = as_text(block[group_col])
            order = (
                block.assign(_k=keys)
                .groupby("_k", sort=False)["q_date"]
                .min()
                .sort_values(kind="mergesort")
            )
            members = [(k, block[keys == k]) for k in order.index]

        for key, sub in members:
            mw = sub["mw"].to_numpy(dtype=float)
            free = max(capacity - committed, 0.0)
            need = float(max(committed + mw.sum() - capacity, 0.0))
            sized = need * (1.0 + params.serial_sizing_margin) if method == "serial" else need
            groups.append(
                StudyGroup(
                    key=str(key),
                    locus=locus,
                    region=str(sub["region"].iloc[0]),
                    project_ids=sub["project_id"].tolist(),
                    mw=mw,
                    free_headroom_mw=free,
                    need_mw=need,
                    q_year=int(sub["q_year"].min()),
                    q_days=(sub["q_date"] - Q_DAY_ORIGIN).dt.days.to_numpy(dtype=float),
                )
            )
            capacity += sized
            committed += float(mw.sum())
    return groups


@dataclass
class StudyResult:
    """Per-project assignments plus the upgrades that produced them."""

    assignments: pd.DataFrame
    upgrades: pd.DataFrame

    @property
    def total_upgrade_usd(self) -> float:
        return float(self.upgrades["cost_usd"].sum())

    def per_kw(self) -> pd.Series:
        a = self.assignments
        return a["total_cost_usd"] / (a["mw"] * 1000.0)


def run_study(
    df: pd.DataFrame,
    method: str = "cluster",
    rule: str = "postage_stamp",
    group_col: str = "cluster_key",
    params: CostParams = DEFAULT_PARAMS,
    include_poi: bool = True,
) -> StudyResult:
    """Assign network upgrade cost to every project in `df`.

    `df` must carry project_id, locus, mw, q_date, locus_headroom_mw,
    locus_cost_factor, poi_cost_usd (see costgen.attach_cost_inputs) and, for
    cluster study, the study-group column named by `group_col`.
    """
    if method not in METHODS:
        raise ValueError(f"unknown study method {method!r}; expected one of {METHODS}")
    required = {"project_id", "locus", "mw", "q_date", "locus_headroom_mw"}
    missing = required - set(df.columns)
    if missing:
        raise KeyError(f"run_study needs columns {sorted(missing)}")
    if method == "cluster" and group_col not in df.columns:
        raise KeyError(f"cluster study needs the group column {group_col!r}")

    work = df.sort_values(["locus", "q_date", "project_id"], kind="mergesort")
    rows_pid: list[str] = []
    rows_net: list[float] = []
    rows_group: list[str] = []
    upgrades: list[dict] = []

    for locus, block in work.groupby("locus", sort=False):
        capacity = float(block["locus_headroom_mw"].iloc[0])
        committed = 0.0

        if method == "serial":
            groups = [(pid, sub) for pid, sub in block.groupby("project_id", sort=False)]
            groups.sort(key=lambda kv: (kv[1]["q_date"].iloc[0], kv[0]))
        else:
            keys = as_text(block[group_col])
            order = (
                block.assign(_k=keys)
                .groupby("_k", sort=False)["q_date"]
                .min()
                .sort_values(kind="mergesort")
            )
            groups = [(k, block[keys == k]) for k in order.index]

        for key, members in groups:
            mw = members["mw"].to_numpy(dtype=float)
            free = max(capacity - committed, 0.0)
            need = float(max(committed + mw.sum() - capacity, 0.0))
            if need > 0:
                sized = need * (1.0 + params.serial_sizing_margin) if method == "serial" else need
                cost = upgrade_cost_usd(sized, locus, params)
                capacity += sized
                shares = allocate(cost, mw, free, rule=rule)
                upgrades.append(
                    {
                        "group_key": str(key),
                        "locus": locus,
                        "method": method,
                        "delta_mw": sized,
                        "cost_usd": cost,
                        "n_projects": int(mw.size),
                        "group_mw": float(mw.sum()),
                    }
                )
            else:
                shares = np.zeros(mw.shape)
            committed += float(mw.sum())
            rows_pid.extend(members["project_id"].tolist())
            rows_net.extend(shares.tolist())
            rows_group.extend([str(key)] * mw.size)

    assign = pd.DataFrame(
        {"project_id": rows_pid, "group_key": rows_group, "network_cost_usd": rows_net}
    )
    keep = [
        c
        for c in ("project_id", "region", "entity", "locus", "technology", "mw", "q_date",
                  "q_year", "outcome", "poi_cost_usd", "cluster_key")
        if c in df.columns
    ]
    assign = assign.merge(df[keep], on="project_id", how="left", validate="one_to_one")
    if include_poi and "poi_cost_usd" in assign.columns:
        assign["total_cost_usd"] = assign["network_cost_usd"] + assign["poi_cost_usd"]
    else:
        assign["total_cost_usd"] = assign["network_cost_usd"]
    assign["cost_per_kw"] = assign["total_cost_usd"] / (assign["mw"] * 1000.0)
    assign["network_per_kw"] = assign["network_cost_usd"] / (assign["mw"] * 1000.0)
    assign["method"] = method
    assign["rule"] = rule
    return StudyResult(assignments=assign, upgrades=pd.DataFrame(upgrades))


def reallocate_on_withdrawal(
    mw: np.ndarray,
    survivor: np.ndarray,
    free_headroom_mw: float,
    locus: str,
    rule: str = "postage_stamp",
    treatment: str = "restudy",
    params: CostParams = DEFAULT_PARAMS,
) -> tuple[np.ndarray, float]:
    """Recompute survivor assignments after some group members withdraw.

    Three treatments bracket what a tariff can do with a withdrawn project's
    share of an upgrade that has already been scoped:

        sunk_stays      survivors keep their original shares; the stranded
                        share is absorbed by the transmission owner and, in
                        practice, by ratepayers. Lower bound on the queue tax.
        restudy         the upgrade is re-sized to what the survivors still
                        need and re-priced on the cost curve, then reallocated.
                        Survivors lose the withdrawn projects' economies of
                        scale but not their dollars.
        follows_upgrade the upgrade is already committed at its original size;
                        the entire original cost is reallocated to survivors.
                        Upper bound.

    Returns (survivor cost array aligned to `mw`, upgrade cost actually built).
    """
    mw = np.asarray(mw, dtype=float)
    survivor = np.asarray(survivor, dtype=bool)
    need0 = float(max(mw.sum() - free_headroom_mw, 0.0))
    cost0 = upgrade_cost_usd(need0, locus, params) if need0 > 0 else 0.0
    initial = allocate(cost0, mw, free_headroom_mw, rule=rule)

    out = np.zeros(mw.shape)
    if not survivor.any():
        return out, 0.0

    if treatment == "sunk_stays":
        out[survivor] = initial[survivor]
        return out, cost0
    if treatment == "follows_upgrade":
        s_mw = mw[survivor]
        shares = allocate(cost0, s_mw, free_headroom_mw, rule=rule)
        out[survivor] = shares
        return out, cost0
    if treatment == "restudy":
        s_mw = mw[survivor]
        need1 = float(max(s_mw.sum() - free_headroom_mw, 0.0))
        cost1 = upgrade_cost_usd(need1, locus, params) if need1 > 0 else 0.0
        out[survivor] = allocate(cost1, s_mw, free_headroom_mw, rule=rule)
        return out, cost1
    raise ValueError(f"unknown withdrawal treatment {treatment!r}")


def initial_assignment(
    mw: np.ndarray,
    free_headroom_mw: float,
    locus: str,
    rule: str = "postage_stamp",
    params: CostParams = DEFAULT_PARAMS,
) -> np.ndarray:
    """Group assignment before anyone withdraws; the denominator of inflation."""
    need = float(max(np.asarray(mw, float).sum() - free_headroom_mw, 0.0))
    cost = upgrade_cost_usd(need, locus, params) if need > 0 else 0.0
    return allocate(cost, mw, free_headroom_mw, rule=rule)
