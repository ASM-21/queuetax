"""Allocation engine tests.

These are arithmetic tests on hand-built groups, where the right answer can be
worked out on paper. Everything downstream inherits whatever this module gets
wrong, so the invariants (conservation, ordering, degenerate cases) are pinned
explicitly rather than assumed.
"""

from __future__ import annotations

import numpy as np
import pytest

from conftest import toy_frame
from queuetax.shared import cost_model
from queuetax.shared.costgen import DEFAULT_PARAMS


def test_excess_mw_matches_hand_calculation():
    # Members of 30, 40 and 100 MW against 50 MW of free headroom: the first
    # fits entirely, the second contributes 20, the third all 100.
    ex = cost_model.excess_mw(np.array([30.0, 40.0, 100.0]), 50.0)
    assert ex == pytest.approx([0.0, 20.0, 100.0])
    assert ex.sum() == pytest.approx(170.0 - 50.0)


def test_excess_mw_with_no_headroom_is_the_capacity_itself():
    ex = cost_model.excess_mw(np.array([10.0, 20.0]), 0.0)
    assert ex == pytest.approx([10.0, 20.0])


def test_allocation_conserves_the_upgrade_cost():
    mw = np.array([30.0, 40.0, 100.0])
    for rule in cost_model.RULES:
        shares = cost_model.allocate(1_000_000.0, mw, 50.0, rule=rule)
        assert shares.sum() == pytest.approx(1_000_000.0)
        assert (shares >= 0).all()


def test_postage_stamp_is_pro_rata_by_capacity():
    mw = np.array([100.0, 300.0])
    shares = cost_model.allocate(400.0, mw, 0.0, rule="postage_stamp")
    assert shares == pytest.approx([100.0, 300.0])


def test_participant_funding_spares_members_inside_the_headroom():
    mw = np.array([30.0, 40.0, 100.0])
    shares = cost_model.allocate(1200.0, mw, 50.0, rule="participant_funded")
    # Excess is 0 / 20 / 100 of 120 total.
    assert shares == pytest.approx([0.0, 200.0, 1000.0])


def test_hybrid_sits_between_the_two_rules():
    mw = np.array([30.0, 40.0, 100.0])
    pf = cost_model.allocate(1200.0, mw, 50.0, rule="participant_funded")
    ps = cost_model.allocate(1200.0, mw, 50.0, rule="postage_stamp")
    hy = cost_model.allocate(1200.0, mw, 50.0, rule="hybrid")
    assert (np.minimum(pf, ps) <= hy + 1e-9).all()
    assert (hy <= np.maximum(pf, ps) + 1e-9).all()


def test_rules_coincide_once_the_locus_is_saturated():
    """With no free headroom left, cost causation and socialization are the
    same arithmetic. Track 4's within-cluster null result rests on this."""
    mw = np.array([50.0, 150.0, 25.0])
    pf = cost_model.allocate(900.0, mw, 0.0, rule="participant_funded")
    ps = cost_model.allocate(900.0, mw, 0.0, rule="postage_stamp")
    assert pf == pytest.approx(ps)


def test_allocation_rejects_an_unknown_rule():
    with pytest.raises(ValueError):
        cost_model.allocate(100.0, np.array([1.0]), 0.0, rule="socialism")


def test_zero_cost_allocates_nothing():
    assert cost_model.allocate(0.0, np.array([10.0, 20.0]), 0.0).sum() == 0.0


def _one_locus(sizes, headroom, dates=None):
    dates = dates or [f"2020-0{i + 1}-01" for i in range(len(sizes))]
    return toy_frame(
        [
            {
                "project_id": f"P{i}",
                "locus": "TESTCO | Berks, PA",
                "mw": mw,
                "q_date": d,
                "locus_headroom_mw": headroom,
            }
            for i, (mw, d) in enumerate(zip(sizes, dates))
        ]
    )


def test_serial_study_charges_the_project_that_crosses_the_threshold():
    df = _one_locus([40.0, 40.0, 40.0], headroom=50.0)
    res = cost_model.run_study(df, method="serial", rule="participant_funded")
    paid = res.assignments.set_index("project_id")["network_cost_usd"]
    assert paid["P0"] == 0.0
    assert paid["P1"] > 0 and paid["P2"] > 0


def test_cluster_study_spreads_the_same_shortfall_across_the_group():
    df = _one_locus([40.0, 40.0, 40.0], headroom=50.0)
    res = cost_model.run_study(df, method="cluster", rule="postage_stamp")
    paid = res.assignments.set_index("project_id")["network_cost_usd"]
    assert paid.min() > 0
    assert paid.std() == pytest.approx(0.0, abs=1e-6)


def test_cluster_study_triggers_fewer_and_larger_upgrades():
    df = _one_locus([40.0] * 6, headroom=50.0)
    serial = cost_model.run_study(df, method="serial", rule="participant_funded")
    cluster = cost_model.run_study(df, method="cluster", rule="postage_stamp")
    assert len(cluster.upgrades) < len(serial.upgrades)
    assert cluster.total_upgrade_usd < serial.total_upgrade_usd


def test_a_project_inside_the_headroom_pays_nothing_under_either_method():
    df = _one_locus([10.0], headroom=500.0)
    for method, rule in (("serial", "participant_funded"), ("cluster", "postage_stamp")):
        res = cost_model.run_study(df, method=method, rule=rule)
        assert res.assignments["network_cost_usd"].sum() == 0.0


def test_enumerate_groups_consumes_locus_capacity_in_queue_order():
    df = _one_locus([40.0, 40.0, 40.0], headroom=50.0)
    df["cluster_key"] = ["A", "A", "B"]
    groups = cost_model.enumerate_groups(df, method="cluster")
    first, second = groups[0], groups[1]
    assert first.free_headroom_mw == pytest.approx(50.0)
    assert first.need_mw == pytest.approx(30.0)
    # The second group finds nothing left: the first consumed the headroom and
    # its own upgrade sized exactly to the shortfall.
    assert second.free_headroom_mw == pytest.approx(0.0)
    assert second.need_mw == pytest.approx(40.0)


def test_enumerate_groups_matches_run_study_group_membership(small_frame):
    groups = cost_model.enumerate_groups(small_frame, method="cluster")
    assert sum(g.size for g in groups) == len(small_frame)
    res = cost_model.run_study(small_frame, method="cluster", rule="postage_stamp")
    assert set(res.assignments["project_id"]) == set(small_frame["project_id"])


def test_run_study_rejects_a_missing_group_column(small_frame):
    with pytest.raises(KeyError):
        cost_model.run_study(small_frame.drop(columns=["cluster_key"]), method="cluster")


def test_withdrawal_treatments_are_ordered():
    mw = np.array([100.0, 100.0, 100.0])
    survivor = np.array([True, False, False])
    kwargs = dict(mw=mw, survivor=survivor, free_headroom_mw=50.0, locus="L",
                  rule="postage_stamp", params=DEFAULT_PARAMS)
    sunk, _ = cost_model.reallocate_on_withdrawal(treatment="sunk_stays", **kwargs)
    restudy, _ = cost_model.reallocate_on_withdrawal(treatment="restudy", **kwargs)
    committed, _ = cost_model.reallocate_on_withdrawal(treatment="follows_upgrade", **kwargs)
    assert sunk.sum() <= restudy.sum() <= committed.sum()


def test_committed_upgrade_hands_survivors_the_entire_original_cost():
    mw = np.array([100.0, 100.0])
    survivor = np.array([True, False])
    paid, cost = cost_model.reallocate_on_withdrawal(
        mw=mw, survivor=survivor, free_headroom_mw=0.0, locus="L",
        treatment="follows_upgrade", rule="postage_stamp"
    )
    assert paid.sum() == pytest.approx(cost)


def test_restudy_can_erase_the_upgrade_entirely():
    """If the survivors fit under the headroom, there is nothing left to build."""
    mw = np.array([100.0, 100.0])
    survivor = np.array([True, False])
    paid, cost = cost_model.reallocate_on_withdrawal(
        mw=mw, survivor=survivor, free_headroom_mw=120.0, locus="L", treatment="restudy"
    )
    assert paid.sum() == 0.0 and cost == 0.0


def test_no_survivors_means_nobody_pays():
    paid, _ = cost_model.reallocate_on_withdrawal(
        mw=np.array([100.0]), survivor=np.array([False]), free_headroom_mw=0.0, locus="L"
    )
    assert paid.sum() == 0.0


def test_unknown_treatment_raises():
    with pytest.raises(ValueError):
        cost_model.reallocate_on_withdrawal(
            mw=np.array([1.0]), survivor=np.array([True]), free_headroom_mw=0.0,
            locus="L", treatment="hand-waving"
        )
