"""Tests for the outside-evidence round of September 2026.

Each test pins a correction that research against real 2024-2026 outcomes
forced, so none of them can silently regress: the signed share's second
revision, the exemption's overstatement, the ambiguity in "coverage", the
withdrawn corroboration claim, and the external mechanism checks.
"""

from __future__ import annotations

import csv
from pathlib import Path

import pytest

from queuetax.shared import evidence, milestones

ROOT = Path(__file__).resolve().parents[1]


# --- the evidence ledger ----------------------------------------------------

def test_every_ledger_row_is_sourced():
    """A figure without a URL, a date and a primary/secondary label is an
    assertion, not evidence."""
    with evidence.PATH.open(newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) >= 20
    for row in rows:
        assert row["url"].startswith("https://"), row["id"]
        assert row["date"], row["id"]
        assert row["source_type"] in {"primary", "secondary"}, row["id"]


def test_the_lbnl_anchor_has_one_definition():
    """The calibration-target duplication found in the close-out audit must not
    recur: milestones reads the 41% from the ledger rather than carrying it."""
    src = (ROOT / "queuetax" / "shared" / "milestones.py").read_text()
    assert "0.41" not in src
    assert 'evidence.value("lbnl_2026_post_ia_withdrawn_capacity")' in src


def test_ledger_values_reproduce_the_published_figures():
    assert evidence.destination_share(2025) == pytest.approx(0.234, abs=0.001)
    assert evidence.destination_share(2024) == 0.0
    spp = evidence.value("spp_disis2024_withdrawn_allocated") / evidence.value(
        "spp_disis2024_allocated")
    assert spp == pytest.approx(0.639, abs=0.001)


# --- the signed share, revised twice ----------------------------------------

def test_recording_rate_is_measured_on_projects_that_must_have_signed(full_frame):
    """Every operational project signed an agreement, so the share carrying a
    date is the recording rate."""
    coverage = milestones.agreement_date_coverage(full_frame)
    assert coverage["ERCOT"] > 0.9
    assert coverage["PJM"] == 0.0
    assert coverage["West"] < 0.5, "the region whose missing dates biased the old estimate"


def test_all_three_estimates_are_published_and_ordered(full_frame):
    m = milestones.signed_share_after_agreement_milestone(full_frame)
    assert m["raw_share"] < m["share"] < m["implied_share"] <= 1.0
    assert set(m["informative_regions"]) == {"CAISO", "ERCOT", "MISO"}
    assert m["share"] == pytest.approx(0.1205, abs=0.005)


def test_this_release_under_records_post_agreement_withdrawals(full_frame):
    """A data finding: far fewer agreement-signers withdraw here than in
    Berkeley Lab's 2026 edition."""
    here = milestones.post_agreement_withdrawal_share(full_frame)["by_capacity"]
    assert here < evidence.value("lbnl_2026_post_ia_withdrawn_capacity") / 2


# --- track 10 after the corrections -----------------------------------------

def test_coverage_is_bracketed_and_never_reaches_full_recovery(results):
    sweep = results["track10_penalty"]["signed_share_sweep"]
    plausible = [r for r in sweep if "falsified" not in r["label"]]
    assert all(r["coverage_ratio"] < 0.70 for r in plausible)
    ordered = sorted(sweep, key=lambda r: r["signed_share"])
    assert [r["coverage_ratio"] for r in ordered] == sorted(r["coverage_ratio"] for r in ordered)


def test_the_f13_retraction_holds_across_every_plausible_signed_share(results):
    payload = results["track10_penalty"]
    implied = payload["signed_share_measurement"]["implied_share"]
    assert payload["cooperation_holds_up_to_signed_share"] >= implied
    falsified = [r for r in payload["signed_share_sweep"] if "falsified" in r["label"]][0]
    assert falsified["instruments_cooperate"] is False


def test_rule_based_exemptions_are_narrow(results):
    """Applied as the actual rules, the exemption excuses a few percent of
    withdrawals, not the quarter an earlier random-share sweep assumed."""
    sens = results["track10_penalty"]["sensitivities"]
    headline = results["track10_penalty"]["headline"]["coverage_ratio"]
    for rule in ("exemption_rule_pjm", "exemption_rule_order2023_on_network"):
        assert sens[rule]["share_of_withdrawals_exempt_by_rule"] < 0.10, rule
        assert headline - sens[rule]["coverage_ratio"] < 0.03, rule
    assert sens["exempt_25pct"]["coverage_ratio"] < sens["exemption_rule_pjm"]["coverage_ratio"]


def test_delivered_coverage_is_reported_beside_collected(results):
    d = results["track10_penalty"]["destination"]
    assert d["net_coverage_at_caiso_2025"] < d["gross_coverage"] / 3
    assert d["net_coverage_at_caiso_2025"] == pytest.approx(
        d["gross_coverage"] * d["caiso_2025_share_to_upgrades"])


def test_current_cohort_timing_barely_moves_coverage(results):
    timing = results["track10_penalty"]["agreement_timing"]
    assert timing["recent_cohort_agreement_day"] > timing["pooled_agreement_day"]
    headline = results["track10_penalty"]["headline"]["coverage_ratio"]
    assert abs(timing["coverage_at_recent_cohort_timing"] - headline) < 0.03


# --- external mechanism checks ----------------------------------------------

def test_external_validation_publishes_its_failures(results):
    ext = results["external_validation"]
    assert ext["n_checks"] == 6
    assert ext["checks"]["stranded_share"]["verdict"] == "pass"
    assert ext["checks"]["post_decision_cost_jumps"]["verdict"] == "pass"
    assert ext["checks"]["penalties_short_of_shift"]["verdict"] == "pass"
    assert ext["checks"]["withdrawal_clustering"]["verdict"] == "fail"
    assert ext["n_fail"] >= 1, "a scorecard that never fails is not checking anything"


def test_real_withdrawals_are_burstier_than_the_model(results):
    clustering = results["external_validation"]["checks"]["withdrawal_clustering"]
    assert clustering["real_range"][1] > 2 * clustering["model_range"][1]


def test_the_withdrawn_corroboration_claim_stays_withdrawn():
    """Heidari (2026) measures amplification of withdrawals, not cost borne by
    survivors. The docs must not set the two side by side as agreement again."""
    text = " ".join((ROOT / "RELATED-WORK.md").read_text().split())
    assert "the comparison has been withdrawn" in text
    findings = " ".join((ROOT / "FINDINGS.md").read_text().split())
    assert "Corroborated independently" not in findings
