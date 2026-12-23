"""Withdrawal bursts (ROADMAP 3.8) and the signed-share threshold sweep.

The burst model must leave the headline untouched when it is off, move timing
co-occurrence without moving its level when it is on, and its calibration
must recover a burst share it was handed. The results tests pin the answer to
the pre-registered question, so a rerun that flips it fails here and forces
the documents to change with it.
"""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from queuetax.shared import bursts, external_validation, hazard, milestones
from queuetax.shared.cost_model import Q_DAY_ORIGIN, enumerate_groups
from queuetax.tracks import track2_cascade as t2


def test_bursts_off_is_bit_identical_to_the_headline_model(small_frame):
    cfg = t2.CascadeConfig(n_draws=30)
    base = t2.simulate(small_frame, cfg)
    for off in (0.0, {}, {"ISO-NE": 0.0, "ERCOT": 0.0}):
        pd.testing.assert_frame_equal(base, t2.simulate(small_frame, replace(cfg, burst_share=off)))


def test_synchronize_moves_exactly_the_burst_share():
    rng = np.random.default_rng(0)
    tenure = np.full((2000, 5), 900.0)
    q_days = np.array([0.0, 30.0, 60.0, 90.0, 120.0])
    shared = np.full(2000, 400.0)
    out = bursts.synchronize(tenure, q_days, shared, 0.3, rng, jitter=0.0)
    moved = out != 900.0
    assert abs(moved.mean() - 0.3) < 0.02
    # A synchronized member withdraws ON the cohort's calendar date, so its
    # tenure is that date minus its own request date.
    assert np.allclose((out + q_days)[moved], 400.0)
    unchanged = bursts.synchronize(tenure, q_days, shared, 0.0, np.random.default_rng(0))
    assert np.array_equal(unchanged, tenure)


def test_a_shared_date_before_a_request_is_clipped_not_negative():
    out = bursts.synchronize(np.full((10, 2), 900.0), np.array([0.0, 500.0]),
                             np.full(10, 100.0), 1.0, np.random.default_rng(1), jitter=0.0)
    assert (out >= 1.0).all()


def test_bursts_move_co_occurrence_not_the_level_of_late_withdrawal(small_frame):
    cfg = t2.CascadeConfig(n_draws=60)
    ind = t2.simulate(small_frame, cfg)
    bur = t2.simulate(small_frame, replace(cfg, burst_share=0.6))

    def late(g):
        return np.average(g["post_scope_withdrawal_share"], weights=g["size"])

    assert abs(late(bur) - late(ind)) < 0.02


def test_every_study_group_belongs_to_a_cohort(small_frame):
    anchors = bursts.cohort_anchor_days(small_frame)
    for group in enumerate_groups(small_frame, method="cluster"):
        assert bursts.cohort_of_group(group) in anchors
        assert group.q_days is not None and group.q_days.size == group.size


def test_bursts_refuse_study_groups_without_windows(small_frame):
    cfg = t2.CascadeConfig(n_draws=5, burst_share=0.5, group_col="real_cluster_key")
    with pytest.raises(ValueError):
        t2.simulate(small_frame, cfg)


def test_more_synchronization_means_burstier_withdrawals(small_frame):
    samplers, _ = hazard.region_tenure_samplers(small_frame)
    anchors = bursts.cohort_anchor_days(small_frame)
    w = bursts.dated_withdrawals(small_frame)
    w = w[w["region"] == "ISO-NE"]
    curve = [
        np.mean([bursts.simulated_dispersion(w, anchors, samplers["ISO-NE"], omega,
                                             np.random.default_rng([7, rep]))
                 for rep in range(4)])
        for omega in (0.0, 0.5, 1.0)
    ]
    assert curve[0] < curve[1] < curve[2]


def test_the_calibration_recovers_a_planted_burst_share(full_frame):
    """Plant omega = 0.5 into real ISO-NE request dates, then fit it back."""
    planted = 0.5
    region = full_frame[full_frame["region"] == "ISO-NE"].copy()
    samplers, _ = hazard.region_tenure_samplers(full_frame)
    anchors = bursts.cohort_anchor_days(full_frame)
    rng = np.random.default_rng(99)
    w = bursts.dated_withdrawals(region)
    own = samplers["ISO-NE"].sample(len(w), rng)
    cohorts = bursts.cohort_of(w)
    names = cohorts.unique()
    shared = cohorts.map(anchors).to_numpy(float) + cohorts.map(
        dict(zip(names, samplers["ISO-NE"].sample(len(names), rng)))).to_numpy(float)
    q = (w["q_date"] - Q_DAY_ORIGIN).dt.days.to_numpy(float)
    tenure = np.where(rng.random(len(w)) < planted,
                      np.maximum(shared - q + rng.uniform(-15, 15, len(w)), 1.0), own)
    # Floor to whole seconds: pandas 3 stores these columns at microsecond
    # resolution and refuses a lossy nanosecond assignment.
    planted_dates = (w["q_date"] + pd.to_timedelta(tenure, unit="D")).dt.floor("s")
    region.loc[w.index, "wd_date"] = planted_dates

    fitted = bursts.calibrate(region, reps=6)["by_region"][0]
    assert abs(fitted["omega"] - planted) < 0.2, fitted["omega"]


def test_the_clustering_check_compares_the_same_events(full_frame):
    """Both sides of the external check count the same withdrawals."""
    out = external_validation.withdrawal_clustering(full_frame)
    dated = bursts.dated_withdrawals(full_frame).groupby("region").size()
    for row in out["by_region"]:
        assert row["n"] == dated[row["region"]]


def test_the_signed_share_threshold_sweep_is_consistent(full_frame):
    rows = milestones.signed_share_by_threshold(full_frame)
    default = milestones.signed_share_after_agreement_milestone(full_frame)
    at_default = [r for r in rows if r["min_coverage"] == milestones.MIN_AGREEMENT_DATE_COVERAGE]
    assert at_default and at_default[0]["signed_share"] == pytest.approx(default["share"])
    # A stricter bar can only drop regions.
    for looser, stricter in zip(rows, rows[1:]):
        assert set(stricter["regions"]) <= set(looser["regions"])


# --- published results -------------------------------------------------------

def test_the_burst_experiment_answers_its_preregistered_question(results, full_run_only):
    b = results["track2_cascade"]["withdrawal_bursts"]
    assert b["criterion_met_system"] is False
    assert b["criterion_met_any_region"] is False
    assert max(b["region_p95_rise"].values()) < 0.05
    # A study group's own 95th percentile is saturated under either model, so
    # it cannot discriminate; the documents must not lean on it.
    assert b["group_p95_saturated"] is True
    # Bursts widen the regional spread rather than lift its top.
    assert max(b["region_interval_widening"].values()) > 1.3


def test_bursts_leave_the_level_of_late_withdrawal_alone(results, full_run_only):
    variants = results["track2_cascade"]["withdrawal_bursts"]["variants"]
    shares = [v["post_scope_withdrawal_share"] for v in variants.values()]
    assert max(shares) - min(shares) < 0.005


def test_the_region_without_cluster_decision_points_is_not_bursty(results, full_run_only):
    """ERCOT studies requests individually rather than in clusters with shared
    decision points, and its withdrawals need no synchronization to match."""
    rows = {r["region"]: r for r in
            results["track2_cascade"]["withdrawal_bursts"]["calibration"]["by_region"]}
    assert rows["ERCOT"]["omega"] < 0.05
    assert min(rows[r]["omega"] for r in ("PJM", "MISO", "CAISO")) > 0.3


def test_the_strict_recording_bar_is_priced_in_the_sweep(results):
    payload = results["track10_penalty"]
    strict = [r for r in payload["signed_share_sweep"] if "84%" in r["label"]]
    assert len(strict) == 1
    thresholds = payload["signed_share_measurement"]["by_threshold"]
    assert all(r["signed_share"] < 0.30 for r in thresholds)
