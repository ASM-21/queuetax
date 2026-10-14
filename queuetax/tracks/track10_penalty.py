"""Track 10 -- is the Order 2023 withdrawal penalty sized to the harm it offsets?

Question: FERC set withdrawal penalties at 5%, 10% and 20% of a project's
assigned network upgrade cost, escalating by how far the project got before it
left. Those funds are not revenue for the transmission provider; Order No. 2023
requires them to be distributed within the same cluster and used to offset the
increase in network upgrade costs borne by the customers who stayed. So the
penalty is a transfer aimed squarely at the cost shift track 2 measures, and
the natural question is whether it is big enough to cover it.

The regulatory mechanism, which the model follows rather than invents:

    tier by phase        2x study costs if the project leaves during the
                         cluster study, then 5% of assigned network upgrade
                         cost during cluster restudy, 10% during the facilities
                         study, and 20% for terminating an executed agreement
                         before commercial operation
    materiality          no penalty unless the withdrawal materially affects
                         another request in the same cluster
    use of proceeds      first to fund studies and restudies for the remaining
                         customers, then to offset their network upgrade cost
                         increases, then refunded
    exemption            no penalty where the customer withdraws following a
                         significant and unanticipated increase in its own
                         costs. FERC narrowed this on rehearing: Order No.
                         2023-A declined to allow penalty-free withdrawal for
                         customers receiving network upgrade cost estimates
                         over a threshold, and declined to include network
                         upgrade costs in the exemption calculation. MISO
                         struck its own equivalent provision, which had allowed
                         penalty-free exit on a cost increase above 50% and
                         $20,000/MW. The exemption sweep below is therefore an
                         UPPER BOUND on a provision the Commission has already
                         narrowed, not a likely case

Two of those provisions do real work here. Materiality means the penalty is
only collected in exactly the cases where the model finds a cost shift, which
is a clean alignment rather than an assumption. The exemption would cut the other way if it were broad, since the projects most
likely to leave are the ones facing a cost spike. It is not broad: FERC
declined on rehearing to extend penalty-free withdrawal to large network
upgrade cost estimates. The sweep is reported as a bound on that provision, not
as an expected case.

What this track can and cannot say. It cannot say whether penalties are
collectible in practice, whether providers assess them consistently, or what
deposits are actually on hand; Order No. 2023-A caps a penalty at the amount
collected from customers, and this model has no deposit ledger. What it can say
is whether the tiers are the right ORDER OF MAGNITUDE against the cost shift
they exist to offset, on a real queue population.

Sources: FERC Order No. 2023 and Order No. 2023-A, as summarized by FERC's own
explainer and by contemporaneous law firm analyses; see POLICY.md.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np
import pandas as pd

from ..shared import hazard, milestones
from ..shared.cost_model import enumerate_groups
from ..shared.costgen import DEFAULT_PARAMS, CostParams, locus_cost_factor
from . import track2_cascade as t2

#: Penalty as a share of the withdrawing project's assigned network upgrade
#: cost, by the phase it reached. The cluster-study tier is set on study costs
#: rather than upgrade costs and is not modeled: withdrawals that early never
#: enter a scoped upgrade here, so they shift no cost and need no offset.
PENALTY_TIERS = {"restudy": 0.05, "facilities": 0.10, "post_agreement": 0.20}


@dataclass
class PenaltyConfig:
    """Phase boundaries in queue tenure, anchored to observed milestones."""

    #: Cluster study completes and the restudy phase opens.
    scope_day: float = 547.0
    #: Facilities study follows the restudy by roughly one study cycle.
    facilities_day: float = 727.0
    #: Agreement executed. Defaults to the observed request-to-agreement median.
    agreement_day: float | None = None
    #: Apply the exemption for customers who leave after a cost spike. The
    #: model has no cost-shock process, so this is applied as a share of
    #: withdrawals exempted, swept rather than assumed.
    exempt_share: float = 0.0
    #: Share of long-tenure withdrawals that had actually signed an agreement.
    #: None reproduces the original assumption, that every project withdrawing
    #: after the agreement milestone had signed and so owes the 20% tier. The
    #: real queue contradicts that: in the regions that report agreement dates,
    #: only 9.3% of projects withdrawing after that milestone had signed one.
    #: Unsigned long-tenure withdrawals are charged the facilities-study tier.
    signed_share_long_tenure: float | None = None
    #: Cost-increase exemption, applied as a rule rather than a random share.
    #: None: no exemption triggers, which is the rule as clarified, since Order
    #: No. 2023-A declined to count network upgrade costs toward the exemption
    #: and this model's only moving cost is network upgrades.
    #: "order2023_on_network": the 25% (restudy) and 100% (facilities)
    #: thresholds applied to network upgrade increases; an upper bound.
    #: "pjm": PJM's penalty-free exit at Decision Point III, a live rule keyed
    #: on network upgrades: at least 35% AND more than $25,000/MW.
    exemption_rule: str | None = None
    #: Multiplier on observed withdrawal tenures. Order 2023's readiness
    #: requirements are meant to push non-viable projects out earlier, so this
    #: is the lever the reform's other half pulls on.
    tenure_shift: float = 1.0
    n_draws: int = 200
    seed: int = 20260904
    rule: str = "postage_stamp"
    treatment: str = "restudy"
    min_group_size: int = 2
    group_col: str = "cluster_key"
    #: Penalty rates by phase. Defaults to the tiers Order No. 2023 set;
    #: overridden when asking what a different schedule would do.
    tiers: tuple[tuple[str, float], ...] = tuple(PENALTY_TIERS.items())

    @property
    def tier_map(self) -> dict:
        return dict(self.tiers)


def phase_of(tenure: np.ndarray, cfg: PenaltyConfig, agreement_day: float) -> np.ndarray:
    """Map queue tenure onto the interconnection phase the project reached.

    Tenure alone labels everything past the agreement milestone
    `post_agreement`. That label is a CANDIDATE, not a finding: the rule's top
    tier requires an executed agreement, and callers must reclassify all but
    the measured signed share (PenaltyConfig.signed_share_long_tenure). Using
    this function's output directly is the error that inflated F12.
    """
    out = np.full(tenure.shape, "cluster_study", dtype=object)
    out = np.where(tenure > cfg.scope_day, "restudy", out)
    out = np.where(tenure > cfg.facilities_day, "facilities", out)
    out = np.where(tenure > agreement_day, "post_agreement", out)
    return out


def penalty_rate(phase: np.ndarray, tiers: dict | None = None) -> np.ndarray:
    rate = np.zeros(phase.shape, dtype=float)
    for name, value in (tiers or PENALTY_TIERS).items():
        rate = np.where(phase == name, value, rate)
    return rate


def _exempt_by_rule(mw, in_scope, withdrew, tenure, free, cost_of, initial,
                    phases, post_scope, cfg) -> np.ndarray:
    """Which leaving projects are excused because their own cost rose first.

    A project's cost rises when projects ahead of it leave and the upgrade is
    restudied. So the cascade can erode its own penalty base: the more others
    leave, the more of the later leavers are excused. Measured here at the
    moment each project leaves, against the members still in the study then.
    """
    from ..shared import evidence

    n, k = initial.shape
    exempt = np.zeros((n, k), dtype=bool)
    for j in range(k):
        leaving = post_scope[:, j]
        if not leaving.any():
            continue
        present = in_scope & (~withdrew | (tenure >= tenure[:, [j]]))
        need = np.clip((mw[None, :] * present).sum(axis=1) - free, 0.0, None)
        at_exit = cost_of(need) * t2._shares(mw, present, free, cfg.rule)[:, j]
        base = initial[:, j]
        rise = np.divide(at_exit - base, base, out=np.zeros_like(base), where=base > 0)
        if cfg.exemption_rule == "order2023_on_network":
            thr = np.where(phases[:, j] == "restudy",
                           evidence.value("order2023_exempt_cluster_restudy"),
                           np.where(phases[:, j] == "facilities",
                                    evidence.value("order2023_exempt_facilities"), np.inf))
            hit = rise >= thr
        elif cfg.exemption_rule == "pjm":
            per_mw = (at_exit - base) / mw[j]
            hit = ((rise >= evidence.value("pjm_dp3_exempt_pct"))
                   & (per_mw > evidence.value("pjm_dp3_exempt_usd_per_mw"))
                   & (phases[:, j] != "post_agreement"))
        else:
            raise ValueError(f"unknown exemption rule {cfg.exemption_rule!r}")
        exempt[:, j] = leaving & hit
    return exempt


def simulate_group(
    group,
    p_withdraw: float,
    sampler: hazard.TenureSampler,
    cfg: PenaltyConfig,
    agreement_day: float,
    params: CostParams = DEFAULT_PARAMS,
) -> dict | None:
    """Penalties collected against cost shifted, for one study group."""
    mw = group.mw
    k = mw.size
    if k < cfg.min_group_size or group.need_mw <= 0:
        return None

    rng = t2._group_rng(cfg.seed, group.key)
    n = cfg.n_draws
    withdrew = rng.random((n, k)) < p_withdraw
    tenure = sampler.sample(n * k, rng).reshape(n, k)

    in_scope = ~(withdrew & (tenure <= cfg.scope_day))
    survivor = ~withdrew
    free = group.free_headroom_mw
    factor = locus_cost_factor(group.locus, params)

    def cost_of(need: np.ndarray) -> np.ndarray:
        need = np.clip(need, 0.0, None)
        raw = params.fixed_usd + params.scale_usd * np.power(need, params.exponent)
        return np.where(need > 0, raw * factor, 0.0)

    need0 = np.clip((mw[None, :] * in_scope).sum(axis=1) - free, 0.0, None)
    cost0 = cost_of(need0)
    initial = cost0[:, None] * t2._shares(mw, in_scope, free, cfg.rule)

    need1 = np.clip((mw[None, :] * survivor).sum(axis=1) - free, 0.0, None)
    cost1 = cost_of(need1)
    if cfg.treatment == "restudy":
        final = cost1[:, None] * t2._shares(mw, survivor, free, cfg.rule)
    elif cfg.treatment == "follows_upgrade":
        final = cost0[:, None] * t2._shares(mw, survivor, free, cfg.rule)
    else:
        raise ValueError(f"unsupported treatment {cfg.treatment!r}")

    # Cost shifted onto the customers who stayed, per draw. Only increases
    # count: where a restudy leaves survivors better off there is nothing to
    # offset, and the penalty is not a windfall for them either.
    shift = np.clip(((final - initial) * survivor).sum(axis=1), 0.0, None)

    # Penalties are owed only by post-scoping withdrawals, only at the tier for
    # the phase reached, and only where the withdrawal was material, which here
    # means the draw actually shifted cost.
    post_scope = withdrew & (tenure > cfg.scope_day)
    phases = phase_of(tenure, cfg, agreement_day)
    if cfg.signed_share_long_tenure is not None:
        # Tenure past the agreement milestone is not evidence of a signed
        # agreement. Only a measured share of those projects had one.
        signed = rng.random((n, k)) < cfg.signed_share_long_tenure
        phases = np.where((phases == "post_agreement") & ~signed, "facilities", phases)
    rate = penalty_rate(phases, cfg.tier_map)
    owed = rate * initial * post_scope
    share_exempt_by_rule = 0.0
    if cfg.exemption_rule is not None:
        by_rule = _exempt_by_rule(mw, in_scope, withdrew, tenure, free, cost_of,
                                  initial, phases, post_scope, cfg)
        owed = owed * ~by_rule
        share_exempt_by_rule = float(by_rule.sum() / max(post_scope.sum(), 1))
    if cfg.exempt_share > 0:
        exempt = rng.random((n, k)) < cfg.exempt_share
        owed = owed * ~exempt
    collected = owed.sum(axis=1) * (shift > 0)

    return {
        "group_key": group.key,
        "region": group.region,
        "size": k,
        "group_mw": float(mw.sum()),
        "cost_shifted_usd": float(shift.mean()),
        "penalties_collected_usd": float(collected.mean()),
        "share_of_draws_with_shift": float((shift > 0).mean()),
        "initial_survivor_usd": float((initial * survivor).sum(axis=1).mean()),
        "post_scope_withdrawals": float(post_scope.sum() / n),
        "share_exempt_by_rule": share_exempt_by_rule,
    }


def simulate(
    df: pd.DataFrame, cfg: PenaltyConfig | None = None, params: CostParams = DEFAULT_PARAMS
) -> pd.DataFrame:
    cfg = cfg or PenaltyConfig()
    agreement_day = cfg.agreement_day
    if agreement_day is None:
        agreement_day = milestones.request_to_agreement(df)["median_days"]
    probs = t2._withdrawal_probabilities(df, t2.CascadeConfig(seed=cfg.seed))
    samplers, _ = hazard.region_tenure_samplers(df, shift=cfg.tenure_shift)
    groups = enumerate_groups(df, method="cluster", group_col=cfg.group_col, params=params)

    rows = []
    for g in groups:
        row = simulate_group(
            g, probs.get(g.region, 0.75), samplers[g.region], cfg, agreement_day, params
        )
        if row is not None:
            rows.append(row)
    out = pd.DataFrame(rows)
    out.attrs["agreement_day"] = float(agreement_day)
    return out


def coverage(groups: pd.DataFrame) -> dict:
    """Penalties collected as a share of the cost they are meant to offset."""
    shifted = float(groups["cost_shifted_usd"].sum())
    collected = float(groups["penalties_collected_usd"].sum())
    return {
        "n_groups": int(len(groups)),
        "cost_shifted_usd": shifted,
        "penalties_collected_usd": collected,
        "coverage_ratio": float(collected / shifted) if shifted > 0 else float("nan"),
        "shortfall_usd": float(shifted - collected),
        "share_of_groups_with_a_shift": float((groups["cost_shifted_usd"] > 0).mean()),
        "share_of_withdrawals_exempt_by_rule": float(
            (groups["share_exempt_by_rule"] * groups["post_scope_withdrawals"]).sum()
            / max(groups["post_scope_withdrawals"].sum(), 1e-12)
        ) if "share_exempt_by_rule" in groups else 0.0,
    }


def coverage_by_depth(groups: pd.DataFrame) -> list[dict]:
    g = groups.copy()
    g["depth"] = pd.cut(
        g["size"], bins=[2, 3, 5, 10, 20, 10**9], labels=["2", "3-4", "5-9", "10-19", "20+"],
        right=False,
    )
    rows = []
    for depth, block in g.groupby("depth", observed=True):
        shifted = block["cost_shifted_usd"].sum()
        rows.append(
            {
                "depth": str(depth),
                "n_groups": int(len(block)),
                "coverage_ratio": float(block["penalties_collected_usd"].sum() / shifted)
                if shifted > 0 else float("nan"),
                "mean_cost_shifted_usd": float(block["cost_shifted_usd"].mean()),
            }
        )
    return rows


def harm_keyed_schedule(
    df: pd.DataFrame,
    cfg: PenaltyConfig | None = None,
    params: CostParams = DEFAULT_PARAMS,
    max_groups: int | None = None,
) -> dict:
    """What the penalty schedule would look like if it were keyed to harm.

    F13 shows the trouble with pricing a withdrawal by the PHASE it reached:
    the schedule escalates faster than the harm does, so it mis-prices whenever
    withdrawal timing moves. The obvious alternative is to price the harm
    itself, and the harm is computable here.

    For each withdrawing project the model asks a counterfactual: what would the
    customers who stayed have paid if this one project had stayed too? The
    difference is that withdrawal's marginal contribution to their bill.
    Expressed as a share of the withdrawer's own assigned network upgrade cost,
    it is directly comparable to FERC's 5%, 10% and 20% tiers.

    One caveat is structural and is reported rather than hidden: marginal
    contributions computed one project at a time do not sum to the total shift,
    because withdrawals interact. The ratio of the two is reported as
    `attribution_gap`, and a schedule built from marginals would under-recover
    by that factor.
    """
    cfg = cfg or PenaltyConfig()
    agreement_day = cfg.agreement_day or milestones.request_to_agreement(df)["median_days"]
    probs = t2._withdrawal_probabilities(df, t2.CascadeConfig(seed=cfg.seed))
    samplers, _ = hazard.region_tenure_samplers(df, shift=cfg.tenure_shift)
    groups = enumerate_groups(df, method="cluster", group_col=cfg.group_col, params=params)
    if max_groups is not None:
        groups = groups[:max_groups]

    rates_by_phase: dict[str, list[float]] = {k: [] for k in PENALTY_TIERS}
    weights_by_phase: dict[str, list[float]] = {k: [] for k in PENALTY_TIERS}
    total_marginal = 0.0
    total_shift = 0.0

    for group in groups:
        mw = group.mw
        k = mw.size
        if k < cfg.min_group_size or group.need_mw <= 0:
            continue
        rng = t2._group_rng(cfg.seed, group.key)
        n = cfg.n_draws
        withdrew = rng.random((n, k)) < probs.get(group.region, 0.75)
        tenure = samplers[group.region].sample(n * k, rng).reshape(n, k)
        in_scope = ~(withdrew & (tenure <= cfg.scope_day))
        survivor = ~withdrew
        free = group.free_headroom_mw
        factor = locus_cost_factor(group.locus, params)

        def cost_of(need):
            need = np.clip(need, 0.0, None)
            raw = params.fixed_usd + params.scale_usd * np.power(need, params.exponent)
            return np.where(need > 0, raw * factor, 0.0)

        def borne_by(members, payers):
            """What `payers` pay when `members` are the ones being studied."""
            need = np.clip((mw[None, :] * members).sum(axis=1) - free, 0.0, None)
            cost = cost_of(need)
            shares = t2._shares(mw, members, free, cfg.rule)
            return (cost[:, None] * shares * payers).sum(axis=1)

        initial = cost_of(
            np.clip((mw[None, :] * in_scope).sum(axis=1) - free, 0.0, None)
        )[:, None] * t2._shares(mw, in_scope, free, cfg.rule)

        actual = borne_by(survivor, survivor)
        shift = np.clip(actual - (initial * survivor).sum(axis=1), 0, None)
        total_shift += float(shift.mean())
        # The rule collects nothing where a withdrawal had no material impact,
        # and coverage() applies that per draw. Harm rates are computed on the
        # same population, or the schedule they imply will not collect what it
        # claims to: an earlier version averaged over every draw, including the
        # majority that shifted nothing, and so understated the rate needed.
        material = shift > 0

        post_scope = withdrew & (tenure > cfg.scope_day)
        phases = phase_of(tenure, cfg, agreement_day)
        if cfg.signed_share_long_tenure is not None:
            signed = rng.random((n, k)) < cfg.signed_share_long_tenure
            phases = np.where((phases == "post_agreement") & ~signed, "facilities", phases)
        for j in range(k):
            mask = post_scope[:, j]
            if not mask.any():
                continue
            stayed = survivor.copy()
            stayed[:, j] = True
            counterfactual = borne_by(stayed, survivor)
            marginal = np.clip(actual - counterfactual, 0.0, None)
            assigned = initial[:, j]
            valid = mask & (assigned > 0) & material
            if not valid.any():
                continue
            total_marginal += float((marginal * mask * material).mean())
            rate = marginal[valid] / assigned[valid]
            for phase in PENALTY_TIERS:
                sel = phases[valid, j] == phase
                if sel.any():
                    rates_by_phase[phase].extend(rate[sel].tolist())
                    weights_by_phase[phase].extend(assigned[valid][sel].tolist())

    schedule = {}
    for phase, values in rates_by_phase.items():
        if not values:
            continue
        arr = np.array(values)
        weights = np.array(weights_by_phase[phase])
        schedule[phase] = {
            "n": int(arr.size),
            "median_rate": float(np.median(arr)),
            "dollar_weighted_rate": float((arr * weights).sum() / weights.sum()),
            "p90_rate": float(np.quantile(arr, 0.90)),
            "as_written": PENALTY_TIERS[phase],
        }
    gap = float(total_marginal / total_shift) if total_shift > 0 else np.nan
    for phase, row in schedule.items():
        # Marginal contributions over-count the total shift by `gap`, so a
        # schedule set at the raw marginal rate would over-recover. Dividing
        # through gives the flat rate that collects the shift exactly.
        row["normalized_rate"] = row["dollar_weighted_rate"] / gap
    rates = [row["normalized_rate"] for row in schedule.values()]
    return {
        "schedule": schedule,
        "attribution_gap": gap,
        "flat_rate_range": [float(min(rates)), float(max(rates))] if rates else None,
        "escalation_in_harm": (
            float(max(rates) / min(rates)) if rates and min(rates) > 0 else None
        ),
        "escalation_as_written": PENALTY_TIERS["post_agreement"] / PENALTY_TIERS["restudy"],
        "note": (
            "Rates are each withdrawal's marginal contribution to what the "
            "remaining customers pay, as a share of its own assigned network "
            "upgrade cost, which is the unit FERC's tiers use. Marginal "
            "contributions do not sum to the total shift; attribution_gap "
            "reports the ratio."
        ),
    }


def timing_frontier(
    df: pd.DataFrame,
    cfg: PenaltyConfig | None = None,
    params: CostParams = DEFAULT_PARAMS,
    shifts: tuple[float, ...] = (0.6, 0.8, 1.0, 1.25, 1.5),
) -> list[dict]:
    """How the shift and its coverage move together when withdrawals move.

    Order No. 2023 pulls two levers at once, and they act on the same variable.
    Readiness requirements are meant to push non-viable projects out earlier,
    which shrinks the cost shift because a project that leaves before its
    cluster's upgrade is scoped costs nobody anything. But the penalty tiers
    escalate with how far a project got, so the same change moves withdrawals
    into cheaper tiers and collects less.

    The quantity that decides whether the two levers cooperate is neither the
    shift nor the coverage ratio on its own. It is the cost left uncovered.
    """
    cfg = cfg or PenaltyConfig()
    rows = []
    for shift in shifts:
        groups = simulate(df, replace(cfg, tenure_shift=float(shift)), params)
        cov = coverage(groups)
        rows.append(
            {
                "tenure_shift": float(shift),
                "cost_shifted_usd": cov["cost_shifted_usd"],
                "penalties_collected_usd": cov["penalties_collected_usd"],
                "coverage_ratio": cov["coverage_ratio"],
                "uncovered_usd": cov["shortfall_usd"],
            }
        )
    return rows


def timing_neutral_early_tier(
    df: pd.DataFrame,
    cfg: PenaltyConfig | None = None,
    params: CostParams = DEFAULT_PARAMS,
    early_shift: float = 0.6,
    candidates: tuple[float, ...] = (0.05, 0.10, 0.15, 0.20, 0.25, 0.30),
) -> dict:
    """What restudy-phase rate would stop the two instruments fighting.

    Under the tiers as written, pushing withdrawals earlier lowers the cost
    shift but raises the part of it left uncovered, because the schedule
    escalates faster than the harm does. This solves for the restudy-phase rate
    at which an earlier withdrawal distribution leaves no more uncovered cost
    than today's does, which is the rate that makes readiness screening and
    withdrawal penalties pull in the same direction.

    Reported as a bracket from a coarse sweep rather than a point estimate: the
    underlying dollars are modeled, so a second decimal place would be false
    precision.
    """
    cfg = cfg or PenaltyConfig()
    baseline = coverage(simulate(df, cfg, params))["shortfall_usd"]
    rows = []
    for rate in candidates:
        tiers = dict(cfg.tier_map)
        tiers["restudy"] = float(rate)
        early = replace(cfg, tenure_shift=early_shift, tiers=tuple(tiers.items()))
        result = coverage(simulate(df, early, params))
        rows.append(
            {
                "restudy_tier": float(rate),
                "uncovered_usd_at_early_timing": result["shortfall_usd"],
                "coverage_ratio_at_early_timing": result["coverage_ratio"],
                "at_least_as_good_as_today": bool(result["shortfall_usd"] <= baseline),
            }
        )
    qualifying = [r for r in rows if r["at_least_as_good_as_today"]]
    return {
        "baseline_uncovered_usd": baseline,
        "early_shift": early_shift,
        "sweep": rows,
        "lowest_qualifying_tier": (
            min(r["restudy_tier"] for r in qualifying) if qualifying else None
        ),
        "as_written": PENALTY_TIERS["restudy"],
    }


def run(
    df: pd.DataFrame, params: CostParams = DEFAULT_PARAMS, n_draws: int = 200
) -> dict:
    """Coverage under the Order 2023 default, plus the sensitivities that matter."""
    signed = milestones.signed_share_after_agreement_milestone(df)
    # Where the bar for trusting a region's agreement dates sits moves the
    # estimate; the sweep below prices the strictest bar that keeps two regions.
    signed["by_threshold"] = milestones.signed_share_by_threshold(df)
    strict = [r for r in signed["by_threshold"] if r["min_coverage"] == 0.84][0]
    base_cfg = PenaltyConfig(n_draws=n_draws, signed_share_long_tenure=signed["share"])
    # The sweeps run at fewer draws than the headline. Track 2's seed study
    # puts Monte Carlo spread under half a percent, two orders of magnitude
    # below the effects these sweeps measure, so more draws would buy precision
    # that changes no conclusion.
    sweep_cfg = replace(base_cfg, n_draws=max(n_draws // 4, 50))
    base = simulate(df, base_cfg, params)
    out = {
        "signed_share_measurement": signed,
        "policy": {
            "tiers": PENALTY_TIERS,
            "agreement_day": base.attrs["agreement_day"],
            "treatment": base_cfg.treatment,
            "note": (
                "Penalty proceeds are required to be used within the cluster to "
                "offset network upgrade cost increases borne by the customers "
                "who remained, which is the quantity in the denominator here."
            ),
        },
        "headline": coverage(base),
        "by_depth": coverage_by_depth(base),
        "sensitivities": {},
    }

    # Every project pays the lowest tier: the most conservative reading.
    lowest = simulate(df, replace(sweep_cfg, facilities_day=1e9, agreement_day=1e9), params)
    out["sensitivities"]["all_at_lowest_tier"] = coverage(lowest)

    # Every post-scoping withdrawal pays the top tier: the generous reading.
    # Every post-scoping withdrawal treated as a signed-agreement termination.
    # The signed-share reclassification is switched off here, or this bound
    # would quietly stop meaning what its name says.
    highest = simulate(
        df,
        replace(
            sweep_cfg,
            facilities_day=sweep_cfg.scope_day,
            agreement_day=sweep_cfg.scope_day,
            signed_share_long_tenure=None,
        ),
        params,
    )
    out["sensitivities"]["all_at_top_tier"] = coverage(highest)

    # The exemption for customers leaving after their own costs spike, which
    # removes exactly the projects most likely to be leaving.
    for share in (0.25, 0.50):
        exempt = simulate(df, replace(sweep_cfg, exempt_share=share), params)
        out["sensitivities"][f"exempt_{int(share * 100)}pct"] = coverage(exempt)

    # The assumption an earlier version made silently: that every project
    # withdrawing after the agreement milestone had signed and owes 20%.
    everyone = simulate(df, replace(sweep_cfg, signed_share_long_tenure=None), params)
    out["sensitivities"]["every_long_tenure_withdrawal_signed"] = coverage(everyone)
    upper = simulate(
        df, replace(sweep_cfg, signed_share_long_tenure=signed["upper_share"]), params
    )
    out["sensitivities"]["best_reporting_region_signed_share"] = coverage(upper)

    # The signed share is the least certain input in this track. Report the
    # headline and the instrument interaction across everything the data
    # allows, so a reader can see where each conclusion holds.
    sweep = []
    for label, share in (
        ("raw, including low-coverage regions", signed["raw_share"]),
        ("coverage-corrected (default)", signed["share"]),
        (f"recording rate at least 84% ({', '.join(strict['regions'])})",
         strict["signed_share"]),
        (f"best-recorded region ({signed['upper_region']})", signed["upper_share"]),
        ("external anchor, differential missingness", signed["implied_share"]),
        ("every late withdrawer signed (falsified)", None),
    ):
        cfg_now = replace(sweep_cfg, signed_share_long_tenure=share)
        now = coverage(simulate(df, cfg_now, params))
        early = coverage(simulate(df, replace(cfg_now, tenure_shift=0.6), params))
        sweep.append({
            "label": label, "signed_share": 1.0 if share is None else float(share),
            "coverage_ratio": now["coverage_ratio"],
            "uncovered_usd": now["shortfall_usd"],
            "uncovered_usd_earlier_withdrawals": early["shortfall_usd"],
            "instruments_cooperate": bool(early["shortfall_usd"] < now["shortfall_usd"]),
        })
    out["signed_share_sweep"] = sweep
    out["cooperation_holds_up_to_signed_share"] = float(max(
        (r["signed_share"] for r in sweep if r["instruments_cooperate"]), default=0.0))

    # Exemptions as rules rather than a random share.
    for rule in ("order2023_on_network", "pjm"):
        out["sensitivities"][f"exemption_rule_{rule}"] = coverage(
            simulate(df, replace(sweep_cfg, exemption_rule=rule), params)
        )

    # Where the collected money goes. Order No. 2023 routes penalty funds to
    # the remaining customers' studies and shared upgrades; CAISO's recent
    # practice sent most forfeitures to its transmission revenue requirement.
    from ..shared import evidence

    out["destination"] = {
        "gross_coverage": out["headline"]["coverage_ratio"],
        "caiso_2025_share_to_upgrades": evidence.destination_share(2025),
        "caiso_2024_share_to_upgrades": evidence.destination_share(2024),
        "net_coverage_at_caiso_2025": out["headline"]["coverage_ratio"]
        * evidence.destination_share(2025),
        "source": evidence.cite("caiso_2025_to_upgrades"),
    }

    # Agreement timing for current cohorts rather than the pooled median.
    cohorts = milestones.agreement_timing_by_cohort(df)
    recent = [c for c in cohorts if not c["right_censored"]][-1]
    out["agreement_timing"] = {
        "cohorts": cohorts,
        "pooled_agreement_day": base.attrs["agreement_day"],
        "recent_cohort": recent["cohort"],
        "recent_cohort_agreement_day": recent["median_days"],
        "coverage_at_recent_cohort_timing": coverage(
            simulate(df, replace(sweep_cfg, agreement_day=recent["median_days"]), params)
        )["coverage_ratio"],
    }

    # Against the committed-upgrade treatment, where the shift is far larger.
    committed = simulate(df, replace(sweep_cfg, treatment="follows_upgrade"), params)
    out["sensitivities"]["committed_upgrade_treatment"] = coverage(committed)

    frontier = timing_frontier(df, sweep_cfg, params)
    baseline = [r for r in frontier if r["tenure_shift"] == 1.0][0]
    earliest = min(frontier, key=lambda r: r["tenure_shift"])
    out["timing_frontier"] = frontier
    out["timing_neutral_early_tier"] = timing_neutral_early_tier(df, sweep_cfg, params)
    out["harm_keyed_schedule"] = harm_keyed_schedule(df, sweep_cfg, params)
    # Self-check: a schedule set at the harm-keyed flat rate, applied under the
    # rule's own materiality test, should recover the shift. An earlier version
    # of this track failed this check by more than half without knowing it,
    # because it was never run.
    flat = float(sum(out["harm_keyed_schedule"]["flat_rate_range"]) / 2)
    flat_tiers = (("restudy", flat), ("facilities", flat), ("post_agreement", flat))
    out["harm_keyed_schedule"]["flat_rate_recovers"] = coverage(
        simulate(df, replace(sweep_cfg, tiers=flat_tiers), params)
    )["coverage_ratio"]
    out["instrument_interaction"] = {
        "earlier_withdrawals_cut_the_shift_by": float(
            1 - earliest["cost_shifted_usd"] / baseline["cost_shifted_usd"]
        ),
        "earlier_withdrawals_cut_coverage_by": float(
            1 - earliest["coverage_ratio"] / baseline["coverage_ratio"]
        ),
        "earlier_withdrawals_cut_uncovered_cost_by": float(
            1 - earliest["uncovered_usd"] / baseline["uncovered_usd"]
        ),
        "levers_cooperate": bool(earliest["uncovered_usd"] < baseline["uncovered_usd"]),
        "reading": (
            "Readiness screening and withdrawal penalties pull the same lever in "
            "opposite directions: moving withdrawals earlier shrinks the cost "
            "shift and simultaneously moves the remaining withdrawals into "
            "cheaper penalty tiers. Whether the reform nets out is a question "
            "about the cost left uncovered, not about either instrument alone."
        ),
    }
    return out
