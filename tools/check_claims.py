"""Pair every number quoted in the prose with the result file that produces it.

Exits non-zero if a documented figure has drifted from what the pipeline
actually computed, if a required caveat has been deleted, or if a universal
phrasing has appeared outside the places entitled to use one.

    python tools/check_claims.py            # check README.md and FINDINGS.md
    python tools/check_claims.py --list     # print every claim and its value

Why this exists: in carbon-signal-atlas a retracted claim lived only in README
prose, so nothing failed when it stopped being true. A claim that is not
checked by something that can fail is not a claim, it is a habit.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
DOCS = ("README.md", "FINDINGS.md", "FALSIFICATION.md")


def _load(name: str) -> dict:
    path = RESULTS / f"{name}.json"
    if not path.exists():
        raise SystemExit(
            f"missing {path.relative_to(ROOT)}; run python -m queuetax.run_all first"
        )
    return json.loads(path.read_text())


@dataclass
class Claim:
    """One quoted figure, the text that must contain it, and how to recompute it."""

    key: str
    pattern: str
    value: Callable[[], float]
    fmt: Callable[[float], str]
    tolerance: float = 0.0

    def check(self, text: str) -> tuple[bool, str]:
        # Case-insensitive: a claim phrase that starts a sentence in one
        # document and sits mid-sentence in another is the same claim.
        found = re.findall(self.pattern, text, flags=re.I)
        if not found:
            return False, f"claim text not found in the docs: /{self.pattern}/"
        expected = self.value()
        for raw in found:
            try:
                quoted = float(str(raw).replace(",", "").replace("%", "").replace("x", ""))
            except ValueError:
                # A pattern that captures trailing punctuation used to crash
                # the whole guard with a traceback naming no claim.
                return False, f"pattern captured {raw!r}, not a number; tighten /{self.pattern}/"
            if abs(quoted - expected) > self.tolerance:
                return (
                    False,
                    f"quoted {quoted} but results say {self.fmt(expected)} "
                    f"(tolerance {self.tolerance})",
                )
        return True, f"ok ({len(found)} mention(s), value {self.fmt(expected)})"


def build_claims() -> list[Claim]:
    t0 = _load("track0_data")
    t1 = _load("track1_cluster_vs_serial")
    t2 = _load("track2_cascade")
    t3 = _load("track3_readiness")
    t4 = _load("track4_technology")
    t5 = _load("track5_cost_hazard")
    t6 = _load("track6_regional")
    t7 = _load("track7_independent")
    t8 = _load("track8_falsification")
    meta = _load("meta")
    val = _load("validation")
    t9 = _load("track9_utility")
    expo = _load("exponent_robustness")
    by_exponent = {c["exponent"]: c for c in expo["columns"]}
    t10 = _load("track10_penalty")
    anchor = _load("anchor_sensitivity")
    ext = _load("external_validation")
    bursts = t2["withdrawal_bursts"]

    def _region(rows: list, name: str) -> dict:
        return [r for r in rows if r["region"] == name][0]

    def _threshold(track10: dict, bar: float) -> float:
        rows = track10["signed_share_measurement"]["by_threshold"]
        return [r for r in rows if r["min_coverage"] == bar][0]["signed_share"]

    pct = lambda v: f"{v:.1f}%"  # noqa: E731
    mult = lambda v: f"{v:.2f}x"  # noqa: E731
    plain = lambda v: f"{v:g}"  # noqa: E731

    def d(*path, source):
        node = source
        for key in path:
            node = node[key]
        return float(node)

    return [
        Claim("population", r"([\d,]+) interconnection requests",
              lambda: d("n_requests", source=t0), plain),
        Claim("loci", r"([\d,]+) study areas",
              lambda: d("n_loci", source=t0), plain),
        Claim("real_cluster_share", r"([\d.]+)% of requests carry a published cluster label",
              lambda: d("share_with_real_cluster_label", source=t0) * 100, pct, 0.05),
        Claim("dated_share", r"only ([\d.]+)% of withdrawn projects report a withdrawal date",
              lambda: d("dated_subsample_bias", "dated_share", source=t0) * 100, pct, 0.05),
        Claim("t1_pays_less", r"([\d.]+)% of projects are assigned less",
              lambda: d("paired_test_postage_stamp", "share_pays_less_under_cluster",
                        source=t1) * 100, pct, 0.05),
        Claim("t1_pays_more", r"([\d.]+)% are assigned more",
              lambda: d("paired_test_postage_stamp", "share_pays_more_under_cluster",
                        source=t1) * 100, pct, 0.05),
        Claim("t1_saving", r"cuts total upgrade spend by ([\d.]+)%",
              lambda: d("system_totals", "cluster_saving_share", source=t1) * 100, pct, 0.05),
        Claim("t1_saving_linear", r"([\d.]+)% on a linear cost curve",
              lambda: [r for r in t8["attacks"]["d_no_scale_economies"]["table"]
                       if r["exponent"] == 1.0][0]["cluster_saving_share"] * 100, pct, 0.1),
        Claim("validation_network_share",
              r"([\d.]+)% against a published 70-85%",
              lambda: d("checks", "network_share_of_total", "value", source=val) * 100,
              pct, 0.05),
        Claim("t1_saving_implied", r"([\d.]+)% at the exponent implied",
              lambda: by_exponent[0.9]["track1_cluster_saving_share"] * 100, pct, 0.05),
        Claim("expo_cascade_stability",
              r"cascade moves by ([\d.]+)% across the two exponents",
              lambda: expo["stability"]["track2_cascade_follows_upgrade"]["relative_range"] * 100,
              pct, 0.05),
        Claim("expo_saving_stability",
              r"saving moves by ([\d.]+)%",
              lambda: expo["stability"]["track1_cluster_saving_share"]["relative_range"] * 100,
              pct, 0.05),
        Claim("t2_committed", r"pay ([\d.]+)x their original assignment",
              lambda: d("headline", "weighted_inflation_follows_upgrade", source=t2),
              mult, 0.01),
        Claim("t2_restudy", r"([\d.]+)x if the upgrade is re-scoped",
              lambda: d("headline", "weighted_inflation_restudy", source=t2), mult, 0.01),
        Claim("t2_stranded", r"([\d.]+)% of scoped upgrade cost is stranded",
              lambda: d("headline", "stranded_share_of_initial", source=t2) * 100, pct, 0.05),
        Claim("t2_depth", r"([\d.]+)x in groups of twenty or more",
              lambda: [r for r in t2["by_queue_depth"] if r["depth"] == "20+"][0][
                  "weighted_inflation"], mult, 0.01),
        Claim("t3_auc", r"AUC of ([\d.]+) on a later cohort",
              lambda: d("readiness_fit", "auc_out_of_sample", source=t3), plain, 0.01),
        Claim("t3_waste", r"([\d.]+) percentage points of early study capacity",
              lambda: abs(d("real_signal", "waste_change_share_points", source=t3)) * 100,
              pct, 0.05),
        Claim("t3_null", r"the null signal moves it ([\d.]+) points",
              lambda: abs(d("noise_signal", "waste_change_share_points", source=t3)) * 100,
              pct, 0.05),
        Claim("t4_spread", r"spread of \$([\d.]+)/kW across technologies",
              lambda: d("regime_interaction_test", "spread_usd_per_kw", source=t4), plain, 0.5),
        Claim("t5_negative_control", r"hazard ratio of ([\d.]+) per doubling",
              lambda: d("negative_control", "cost_hazard_ratio_per_doubling", source=t5),
              plain, 0.01),
        Claim("t5_implied", r"odds ratio of ([\d.]+) per doubling of assigned cost",
              lambda: d("implied_coupling", "implied_odds_ratio_per_doubling", source=t5),
              plain, 0.01),
        Claim("t6_min", r"ranges from ([\d.]+)x",
              lambda: d("generality", "min_inflation", source=t6), mult, 0.01),
        Claim("t6_max", r"to ([\d.]+)x across the nine regions",
              lambda: d("generality", "max_inflation", source=t6), mult, 0.01),
        Claim("t6_corr", r"correlates with the regional withdrawal rate at r = ([\d.]+)",
              lambda: d("generality", "pearson_r_with_withdrawal_rate", source=t6),
              plain, 0.01),
        Claim("t7_gap", r"agree to within ([\d.]+)%",
              lambda: max(g["relative_gap"] for g in t7["gaps"].values()) * 100, pct, 0.05),
        Claim("t2_coverage",
              r"speaks for ([\d.]+)% of the system's upgrade dollars",
              lambda: d("dollar_coverage", "share_of_upgrade_dollars_multi_member",
                        source=t2) * 100, pct, 0.05),
        Claim("t2_scope_low", r"([\d.]+)x at the observed agreement median",
              lambda: [r for r in t2["scope_day_sensitivity"]
                       if abs(r["scope_day"] - 792.0) < 1][0][
                  "weighted_inflation_follows_upgrade"], mult, 0.01),
        Claim("t2_seed_spread", r"seed-to-seed spread of ([\d.]+)%",
              lambda: d("seed_uncertainty", "spread_share_of_mean", source=t2) * 100,
              pct, 0.05),
        Claim("t8_narrow_coverage",
              r"falls to ([\d.]+)% of upgrade dollars at point-of-interconnection scale",
              lambda: t8["attacks"]["i_narrower_locus"]["attacked_dollar_coverage"] * 100,
              pct, 0.05),
        Claim("t3_calibrated_median", r"observed median of ([\d,]+) days",
              lambda: d("study_duration_calibration", "observed_median_days", source=t3),
              plain, 0.6),
        Claim("meta_tests", r"([\d]+) tests cover the rest",
              lambda: float(meta["n_tests"]), plain),
        # Patterns are matched against whitespace-flattened text, so the code
        # block's alignment collapses to single spaces here.
        Claim("meta_tests_layout", r"tests/ ([\d]+) tests",
              lambda: float(meta["n_tests"]), plain),
        Claim("meta_figures_layout", r"figures/ ([\d]+) figures",
              lambda: float(meta["n_figures"]), plain),
        Claim("t9_spread", r"([\d.]+)x between the highest and lowest of 65 utilities",
              lambda: d("spread", "ratio_max_over_min", source=t9), mult, 0.01),
        Claim("t9_null_spread", r"produces a spread of ([\d.]+)x on its own",
              lambda: d("permutation_null", "null_ratio_mean", source=t9), mult, 0.01),
        Claim("t9_real_share", r"([\d.]+)% of the variance is real structure",
              lambda: d("permutation_null", "share_of_variance_real", source=t9) * 100,
              pct, 0.05),
        Claim("t9_between_region", r"the region explains ([\d.]+)% of utility-level variance",
              lambda: d("variance_decomposition", "between_region_share", source=t9) * 100,
              pct, 0.05),
        Claim("t9_null_between", r"against ([\d.]+)% under random labels",
              lambda: d("permutation_null", "null_between_region_share_mean", source=t9) * 100,
              pct, 0.05),
        Claim("t9_example", r"survivors exposed to ([\d.]+)x",
              lambda: d("worked_example", "weighted_inflation", source=t9), mult, 0.01),
        Claim("t9_example_stranded", r"1\.\d+x and ([\d.]+)% of scoped cost stranded",
              lambda: d("worked_example", "stranded_share_of_initial", source=t9) * 100,
              pct, 0.05),
        Claim("t10_coverage", r"come to ([\d.]+)% of the cost shifted",
              lambda: d("headline", "coverage_ratio", source=t10) * 100, pct, 0.05),
        # Two phrasings, each anchored so it cannot capture a neighbouring bound:
        # an earlier pattern matched "restudy tier, 94.6%" in FINDINGS, where the
        # number after the phrase is the NEXT bound, and the guard caught it.
        Claim("t10_lowest_tier", r"had every withdrawal paid the 5% restudy tier, ([\d.]+)%",
              lambda: t10["sensitivities"]["all_at_lowest_tier"]["coverage_ratio"] * 100,
              pct, 0.05),
        Claim("t10_lowest_tier_findings", r"([\d.]+)% if every withdrawal paid the 5% restudy",
              lambda: t10["sensitivities"]["all_at_lowest_tier"]["coverage_ratio"] * 100,
              pct, 0.05),
        Claim("t10_top_tier", r"20% tier for abandoning a signed agreement, ([\d.]+)%",
              lambda: t10["sensitivities"]["all_at_top_tier"]["coverage_ratio"] * 100,
              pct, 0.05),
        Claim("t10_signed_share", r"([\d.]+)% of projects withdrawing after the median",
              lambda: d("signed_share_measurement", "share", source=t10) * 100, pct, 0.05),
        Claim("t10_raw_signed_share", r"measuring the signed share as ([\d.]+)%",
              lambda: d("signed_share_measurement", "raw_share", source=t10) * 100, pct, 0.05),
        Claim("t10_external_anchor", r"coverage could (?:be as high as|reach) ([\d.]+)%",
              lambda: [r for r in t10["signed_share_sweep"] if "external" in r["label"]][0][
                  "coverage_ratio"] * 100, pct, 0.05),
        Claim("t10_destination_share", r"sent (?:only )?([\d.]+)% of its forfeited funds",
              lambda: d("destination", "caiso_2025_share_to_upgrades", source=t10) * 100,
              pct, 0.05),
        Claim("t10_net_coverage", r"Routed that way, ([\d.]+)% of the shift",
              lambda: d("destination", "net_coverage_at_caiso_2025", source=t10) * 100,
              pct, 0.05),
        Claim("t10_pjm_exempt_share", r"Decision Point III excuses ([\d.]+)% of withdrawals",
              lambda: t10["sensitivities"]["exemption_rule_pjm"][
                  "share_of_withdrawals_exempt_by_rule"] * 100, pct, 0.05),
        Claim("t10_pjm_exempt_coverage", r"and takes coverage to ([\d.]+)%",
              lambda: t10["sensitivities"]["exemption_rule_pjm"]["coverage_ratio"] * 100,
              pct, 0.05),
        Claim("t10_random_exempt", r"random quarter of withdrawals.{0,40}?([\d.]+)%",
              lambda: t10["sensitivities"]["exempt_25pct"]["coverage_ratio"] * 100, pct, 0.05),
        Claim("ext_spp_stranded", r"([\d.]+)% of (?:allocated cost|the cost allocated)",
              lambda: ext["checks"]["stranded_share"]["published"] * 100, pct, 0.05),
        Claim("t10_old_assumption", r"which put coverage at ([\d.]+)%",
              lambda: t10["sensitivities"]["every_long_tenure_withdrawal_signed"]["coverage_ratio"]
              * 100, pct, 0.05),
        Claim("t10_exempt", r"drops coverage to ([\d.]+)%",
              lambda: t10["sensitivities"]["exempt_25pct"]["coverage_ratio"] * 100, pct, 0.05),
        Claim("t10_committed", r"coverage falls to ([\d.]+)%",
              lambda: t10["sensitivities"]["committed_upgrade_treatment"]["coverage_ratio"] * 100,
              pct, 0.05),
        Claim("t10_harm_escalation", r"harm escalates by ([\d.]+)x across phases",
              lambda: d("harm_keyed_schedule", "escalation_in_harm", source=t10), mult, 0.005),
        Claim("t10_attribution_gap", r"over-counting it by ([\d.]+)x",
              lambda: d("harm_keyed_schedule", "attribution_gap", source=t10), mult, 0.01),
        Claim("t10_shift_cut", r"cuts the cost shift by ([\d.]+)%",
              lambda: d("instrument_interaction", "earlier_withdrawals_cut_the_shift_by",
                        source=t10) * 100, pct, 0.05),
        Claim("t10_uncovered_cut", r"cost left uncovered (?:still falls )?by ([\d.]+)%",
              lambda: d("instrument_interaction", "earlier_withdrawals_cut_uncovered_cost_by",
                        source=t10) * 100, pct, 0.05),
        Claim("anchor_level", r"moves the cost level by ([\d.]+)%",
              lambda: d("level_change", source=anchor) * 100, pct, 0.5),
        Claim("anchor_largest", r"no headline by more than ([\d.]+)%",
              lambda: d("largest_absolute_change", source=anchor) * 100, pct, 0.05),
        Claim("anchor_brief_target", r"\$([\d.]+)/kW under the technical brief",
              lambda: d("target_under_technical_brief", "median_usd_per_kw", source=anchor),
              plain, 0.05),
        Claim("t8_survived", r"([\d]+) of ten attacks",
              lambda: float(t8["n_survived"]), plain),
        # --- withdrawal bursts (F15) and the signed-share threshold sweep ---
        Claim("ext_pjm_dispersion_real", r"(\d+(?:\.\d+)?) in PJM against",
              lambda: _region(ext["checks"]["withdrawal_clustering"]["by_region"], "PJM")["real"],
              plain, 0.05),
        Claim("ext_pjm_dispersion_model", r"in PJM against (\d+(?:\.\d+)?)",
              lambda: _region(ext["checks"]["withdrawal_clustering"]["by_region"], "PJM")["model"],
              plain, 0.05),
        # Fitted burst shares, quoted as whole percentages, hence the tolerance.
        *[
            Claim(f"burst_omega_{region}", rf"(\d+)% of {re.escape(region)}'s",
                  (lambda r=region: _region(bursts["calibration"]["by_region"], r)["omega"] * 100),
                  pct, 0.5)
            for region in ("PJM", "MISO", "CAISO", "ISO-NE")
        ],
        Claim("burst_pooled", r"fitted regions' median of ([\d.]+)",
              lambda: bursts["calibration"]["pooled_omega"], plain, 0.005),
        Claim("burst_system_p95", r"The system's moves ([\d.]+) points down",
              lambda: -bursts["system_p95_rise"] * 100, plain, 0.05),
        Claim("burst_largest_region",
              r"(?:largest regional rise is|rises by more than) ([\d.]+) points",
              lambda: max(bursts["region_p95_rise"].values()) * 100, plain, 0.05),
        Claim("burst_miso_widening", r"(?:is|MISO's) ([\d.]+) times as wide",
              lambda: bursts["region_interval_widening"]["MISO"], plain, 0.005),
        Claim("burst_none_stranded", r"strands nothing at all rises by ([\d.]+) points",
              lambda: bursts["group_none_stranded_change"] * 100, plain, 0.05),
        Claim("burst_group_p95", r"own 95th percentile\s+is about ([\d.]+)%",
              lambda: min(v["group_p95_weighted"] for v in bursts["variants"].values()) * 100,
              pct, 1.0),
        Claim("burst_headline_shift", r"the headline moves ([\d.]+)%",
              lambda: abs(bursts["mean_shift"]["weighted_inflation_follows_upgrade"]) * 100,
              pct, 0.05),
        Claim("t10_threshold_west", r"admit West gives ([\d.]+)%",
              lambda: _threshold(t10, 0.30) * 100, pct, 0.05),
        Claim("t10_threshold_ercot", r"ERCOT alone,\s+gives ([\d.]+)%",
              lambda: _threshold(t10, 0.95) * 100, pct, 0.05),
        Claim("t10_threshold_84", r"keeps ERCOT and MISO and gives ([\d.]+)%",
              lambda: _threshold(t10, 0.84) * 100, pct, 0.05),
        Claim("t10_threshold_84_coverage", r"at\s+which coverage is ([\d.]+)%",
              lambda: [r for r in t10["signed_share_sweep"] if "84%" in r["label"]][0][
                  "coverage_ratio"] * 100, pct, 0.05),
    ]


#: Caveats that must survive editing. Deleting one breaks the build.
REQUIRED_CAVEATS = [
    ("costs in this repo are modeled", "the substitution notice must stay in the README"),
    ("no technology term", "track 4 depends on the cost model being technology-blind"),
    ("cannot be used to explain cost escalation",
     "the failed held-out calibration check must stay stated"),
    ("dollar-weighted", "the headline statistic must be named wherever it is quoted"),
    ("synthetic policy counterfactual", "track 3 must stay labelled as a simulation"),
    ("implied by Berkeley Lab's published project-size gradient",
     "the saving range must stay tied to the published evidence that narrows it"),
    ("failures are published, not fixed by re-fitting",
     "the held-out scorecard must keep saying what happens to a failed check"),
    ("slicing noise", "track 9's result is a null and must not be quoted as a finding of variation"),
    ("every dollar here is modeled",
     "the substitution must survive any rewrite of the opening"),
    ("marginal contributions do not sum to the total shift",
     "F14's attribution caveat must stay attached to the recommended rate"),
    ("Retracted: the reform's two instruments do not pull against each other",
     "F13's retraction must stay numbered and visible, not be quietly deleted"),
    ("This finding has been rescoped three times, and all three are on record",
     "F12's revision history must stay attached to its headline"),
    ("Collected is not delivered",
     "coverage must never be quoted without the destination caveat"),
    ("calibration, not a validation",
     "F15's burst share is fitted to the dispersion it reproduces; matching it is "
     "not evidence"),
]

#: Phrasings that overstate what a nine-region, one-country, modeled-cost study
#: can support. Allowed only inside a blockquote that scopes them.
FORBIDDEN_PHRASES = [
    "proves",
    "in every grid",
    "always pays",
    "universal",
    "any interconnection queue",
]


def _flatten(text: str) -> str:
    """Collapse whitespace so a claim survives the prose being re-wrapped.

    Without this, adding a word to a paragraph moves a line break into the
    middle of a claim and the guard reports a missing claim rather than a
    changed number, which trains people to ignore it.
    """
    return re.sub(r"\s+", " ", text)


def check_docs(texts: dict[str, str], verbose: bool = False) -> list[str]:
    failures: list[str] = []
    joined = _flatten("\n".join(texts.values()))

    for claim in build_claims():
        ok, message = claim.check(joined)
        if verbose or not ok:
            print(f"[{'ok ' if ok else 'FAIL'}] {claim.key}: {message}")
        if not ok:
            failures.append(f"{claim.key}: {message}")

    for phrase, why in REQUIRED_CAVEATS:
        if phrase.lower() not in joined.lower():
            failures.append(f"missing required caveat {phrase!r}: {why}")
            print(f"[FAIL] caveat {phrase!r} missing: {why}")
        elif verbose:
            print(f"[ok ] caveat present: {phrase!r}")

    for name, text in texts.items():
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith(">") or stripped.startswith("#"):
                continue  # scoped blockquotes and headings are exempt
            for phrase in FORBIDDEN_PHRASES:
                if re.search(rf"\b{re.escape(phrase)}\b", stripped, flags=re.I):
                    failures.append(f"{name}: overclaiming phrase {phrase!r} in: {stripped[:90]}")
                    print(f"[FAIL] {name}: overclaiming phrase {phrase!r}")
    return failures


def _reject_quick_results() -> str | None:
    """Documented figures are only reproducible from a full pipeline run."""
    path = RESULTS / "run_mode.json"
    if not path.exists():
        return None
    mode = json.loads(path.read_text())
    if mode.get("status") == "running":
        return (
            "results/ came from a pipeline run that did not finish, so some "
            "files are from that run and some from an earlier one. "
            "Run: python -m queuetax.run_all"
        )
    if mode.get("quick"):
        return (
            "results/ was produced by a --quick run "
            f"({mode.get('cascade_draws')} Monte Carlo draws). Documented "
            "figures come from the full pipeline and will not match. "
            "Run: python -m queuetax.run_all"
        )
    pin = json.loads((ROOT / "data" / "queue_source.json").read_text())
    used = mode.get("input")
    if used is None:
        print(
            "[warn] results/ does not record which queue workbook it was computed "
            "from, so it cannot be confirmed as the pinned one. Rerun the pipeline "
            "to record it."
        )
    elif used.get("sha256") != pin["sha256"]:
        return (
            "results/ was computed from a queue workbook with SHA-256 "
            f"{str(used.get('sha256'))[:16]}..., not the pinned file the documented "
            f"figures refer to ({pin['sha256'][:16]}...). "
            "Run: python tools/fetch_data.py, then python -m queuetax.run_all"
        )
    if not mode.get("complete", True):
        # Not fatal: a partial run is the normal way to iterate on one track,
        # and every other result file is still whatever the last full run left.
        print(
            "[warn] results/ came from a partial run "
            f"({', '.join(mode.get('tracks', []))}); other files may predate "
            "your current code."
        )
    return None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Verify documented claims against results/")
    ap.add_argument("--list", action="store_true", help="print every claim checked")
    ap.add_argument("--docs", nargs="*", default=None, help="documents to check")
    args = ap.parse_args(argv)

    problem = _reject_quick_results()
    if problem:
        print(f"[FAIL] {problem}")
        return 2

    names = args.docs or DOCS
    texts = {}
    for name in names:
        path = ROOT / name
        if not path.exists():
            print(f"[FAIL] {name} not found")
            return 1
        texts[name] = path.read_text()

    failures = check_docs(texts, verbose=args.list)
    n_claims = len(build_claims())
    if failures:
        print(f"\n{len(failures)} problem(s) across {n_claims} checked claims")
        return 1
    print(f"\nall {n_claims} claims and {len(REQUIRED_CAVEATS)} caveats verified")
    return 0


if __name__ == "__main__":
    sys.exit(main())
