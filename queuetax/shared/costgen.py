"""Network upgrade cost synthesis.

SUBSTITUTION NOTICE -- READ BEFORE USING ANY NUMBER OUT OF THIS REPO
--------------------------------------------------------------------
LBNL publishes project-level interconnection cost data, free and public, at
emp.lbl.gov. Costs in QueueTax are NOT observed, and the reason is narrower
than earlier versions of this file claimed: the environment this repository was
built in restricts outbound traffic to an allowlist, and the host serving those
workbooks, eta-publications.lbl.gov, is not on it. That is a property of the
sandbox, not of Berkeley Lab, and from an ordinary machine the files download
in seconds. tools/fetch_cost_data.py has the exact URLs and
tools/fit_observed_costs.py turns them into pipeline parameters. They are generated here from a documented engineering cost
curve and calibrated to LBNL's PUBLISHED summary statistics (below).

What is real: the project population, capacities, technologies, counties,
request dates, cluster labels, statuses and withdrawal timing all come from
the LBNL "Queued Up" 2025 release. What is modeled: the dollars.

The consequence for reading results: QueueTax measures how an allocation RULE
redistributes a cost across a REAL queue population. It does not measure the
level of interconnection costs, and no track should be read as doing so.

Two deliberate design constraints keep the modeled dollars from smuggling in
the answers the tracks are supposed to test:

1. No technology term. Cost depends on capacity and on the locus, never on
   whether a project is solar or gas. Any technology gradient found in track 4
   therefore comes from real siting and real size, not from an assumption.

2. No outcome term. Cost does not depend on whether a project withdrew. This
   is why track 5 cannot test whether cost causes withdrawal, and says so.

Calibration anchors (LBNL, published summaries, real):
    PJM 2020-2022, complete projects:  mean $84/kW, median $30/kW
    PJM 2020-2022, active projects:    mean $240/kW, median $85/kW
    PJM 2020-2022, withdrawn projects: mean $599/kW, median $244/kW in the
        technical brief, $156/kW in the Lab's news summary of it
    Network upgrades are the dominant component and the driver of the increase
    ($71/kW complete, $227/kW active, $563/kW withdrawn).
    PJM complete-project mean over 2000-2019: $42/kW, i.e. costs roughly
    doubled into the 2020s.
Source: Berkeley Lab, "Interconnection Cost Analysis in the PJM Territory"
(Seel et al. 2023) and the associated Berkeley Lab news summary.

The first three anchors are used to fit two parameters. The last one is held
out: the model is never told that costs rose over time, so reproducing the
rise is a check on the congestion mechanism rather than a fitted result.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, replace

import numpy as np
import pandas as pd

#: Published LBNL PJM figures used as calibration targets, $/kW.
LBNL_PJM_ANCHORS = {
    "complete_mean": 84.0,
    "complete_median": 30.0,
    "active_mean": 240.0,
    "active_median": 85.0,
    "withdrawn_mean": 599.0,
    # Published two ways by the same lab: $244/kW in the technical brief (the
    # primary source) and $156/kW in its news summary, same $599/kW mean. The
    # shipped calibration sits closest to the news figure; see
    # tools/anchor_sensitivity.py for what the choice does and does not move.
    "withdrawn_median": 156.0,
    "withdrawn_median_technical_brief": 244.0,
    "complete_mean_2000_2019": 42.0,  # held out, see module docstring
}


@dataclass(frozen=True)
class CostParams:
    """Engineering cost curve parameters.

    upgrade cost = locus_factor * (fixed_usd + scale_usd * delta_mw ** exponent)

    `exponent` below 1 encodes the economies of scale that make one jointly
    sized upgrade cheaper than several separately sized ones. 0.7 is the
    conventional power-plant/transmission scaling exponent (the "six-tenths
    rule" family); track 8 re-runs the headline at 0.85 and 1.0.
    """

    fixed_usd: float = 1.6e6
    scale_usd: float = 3.88595e5  # fitted, tools/calibrate_costs.py
    exponent: float = 0.70
    #: Median spare capacity at a locus before any upgrade is triggered, MW.
    headroom_median_mw: float = 120.0
    headroom_sigma: float = 0.85
    #: Lognormal spread of the locus cost multiplier (terrain, voltage class,
    #: distance to the constrained element).
    locus_sigma: float = 1.50  # fitted, tools/calibrate_costs.py
    #: Direct-assignment interconnection facilities cost, $/kW, by technology
    #: class only through project size; the median is technology-neutral.
    poi_median_usd_per_kw: float = 16.0
    poi_sigma: float = 0.60
    #: Serial studies size an upgrade to the requesting project's own worst
    #: case, with no coordination with the projects behind it.
    serial_sizing_margin: float = 0.15
    seed_salt: str = "queuetax-v1"

    def with_(self, **kw) -> "CostParams":
        return replace(self, **kw)


DEFAULT_PARAMS = CostParams()


def _unit_draw(key: str, salt: str) -> float:
    """Deterministic uniform(0,1) from a string key.

    Every stochastic quantity in QueueTax is keyed to a project or locus
    identifier rather than to a call sequence, so results do not depend on the
    order tracks happen to run in, and every track sees the same dollars.
    """
    digest = hashlib.blake2b(f"{salt}::{key}".encode("utf-8"), digest_size=8).digest()
    return (int.from_bytes(digest, "big") + 0.5) / 2**64


def _lognormal_draw(key: str, salt: str, median: float, sigma: float) -> float:
    from scipy.stats import norm

    z = norm.ppf(_unit_draw(key, salt))
    return float(median * np.exp(sigma * z))


def locus_headroom_mw(locus: str, params: CostParams = DEFAULT_PARAMS) -> float:
    """Spare capacity at a locus before the first upgrade is triggered."""
    return _lognormal_draw(
        locus, params.seed_salt + "|headroom", params.headroom_median_mw, params.headroom_sigma
    )


def locus_cost_factor(locus: str, params: CostParams = DEFAULT_PARAMS) -> float:
    """Multiplier on upgrade cost at a locus (terrain, voltage, distance)."""
    return _lognormal_draw(locus, params.seed_salt + "|factor", 1.0, params.locus_sigma)


def upgrade_cost_usd(
    delta_mw: float, locus: str, params: CostParams = DEFAULT_PARAMS
) -> float:
    """Cost of an upgrade that adds `delta_mw` of injection capability."""
    if delta_mw <= 0:
        return 0.0
    raw = params.fixed_usd + params.scale_usd * float(delta_mw) ** params.exponent
    return raw * locus_cost_factor(locus, params)


def poi_cost_usd(project_id: str, mw: float, params: CostParams = DEFAULT_PARAMS) -> float:
    """Direct-assignment interconnection facilities cost for one project.

    Same under every allocation rule and every study methodology: this is the
    portion nobody argues about. Only the network upgrade portion is at stake
    in the tracks.
    """
    per_kw = _lognormal_draw(
        project_id, params.seed_salt + "|poi", params.poi_median_usd_per_kw, params.poi_sigma
    )
    return per_kw * mw * 1000.0


def attach_cost_inputs(df: pd.DataFrame, params: CostParams = DEFAULT_PARAMS) -> pd.DataFrame:
    """Add the per-project and per-locus modeled cost inputs to a queue frame."""
    out = df.copy()
    loci = out["locus"].unique()
    headroom = {l: locus_headroom_mw(l, params) for l in loci}
    factor = {l: locus_cost_factor(l, params) for l in loci}
    out["locus_headroom_mw"] = out["locus"].map(headroom)
    out["locus_cost_factor"] = out["locus"].map(factor)
    out["poi_cost_usd"] = [
        poi_cost_usd(pid, mw, params)
        for pid, mw in zip(out["project_id"].to_numpy(), out["mw"].to_numpy())
    ]
    return out


def summarize_per_kw(costs_usd: pd.Series, mw: pd.Series) -> dict:
    """Mean/median $/kW, the two statistics LBNL reports."""
    per_kw = costs_usd / (mw * 1000.0)
    per_kw = per_kw.replace([np.inf, -np.inf], np.nan).dropna()
    return {
        "mean_usd_per_kw": float(per_kw.mean()),
        "median_usd_per_kw": float(per_kw.median()),
        "p90_usd_per_kw": float(per_kw.quantile(0.90)),
        "n": int(per_kw.size),
    }
