"""Track 9 tests.

The track exists to check whether utility-level exposure is real or an artifact
of slicing a population finely. Its permutation null is the load-bearing part,
so these tests guard the null's construction as much as its result.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from queuetax.tracks import track2_cascade as t2
from queuetax.tracks import track9_utility as t9


@pytest.fixture(scope="module")
def labelled(small_frame):
    groups = t2.simulate(small_frame, t2.CascadeConfig(n_draws=20))
    return t9.attach_utility(groups, small_frame), groups


def test_unlabelled_groups_are_dropped_not_bucketed(labelled):
    """An 'unknown utility' bucket would get compared against real utilities as
    though it were one."""
    lab, groups = labelled
    assert len(lab) <= len(groups)
    assert lab["utility"].notna().all()
    assert "nan" not in set(lab["utility"])


def test_utility_label_is_the_modal_reported_owner_of_the_locus(small_frame):
    groups = t2.simulate(small_frame, t2.CascadeConfig(n_draws=10))
    lab = t9.attach_utility(groups, small_frame)
    for locus, block in lab.groupby("locus"):
        at_locus = small_frame[small_frame["locus"] == locus]["utility"]
        reported = at_locus[at_locus.notna() & (at_locus != "nan")]
        counts = reported.value_counts()
        # Ties are broken by name, matching attach_utility, so the label does
        # not depend on row order.
        top = counts[counts == counts.max()].index.max()
        assert set(block["utility"]) == {top}


def test_loci_split_between_two_owners_are_dropped(small_frame):
    """A county served by two transmission owners cannot be attributed to
    either, so it is excluded rather than assigned to whichever is larger."""
    groups = t2.simulate(small_frame, t2.CascadeConfig(n_draws=10))
    lab = t9.attach_utility(groups, small_frame, min_agreement=0.5)
    strict = t9.attach_utility(groups, small_frame, min_agreement=0.95)
    assert len(strict) <= len(lab)
    assert (lab["agreement"] >= 0.5).all()


def test_small_utilities_are_not_reported(results):
    table = pd.DataFrame(results["track9_utility"]["table"])
    assert (table["n_groups"] >= results["track9_utility"]["min_groups_per_utility"]).all()
    assert len(table) > 30


def test_permutation_null_preserves_region_and_group_counts(labelled):
    """The shuffle must destroy only the utility-to-group association."""
    lab, _ = labelled
    rng = np.random.default_rng(0)
    shuffled = lab.copy()
    shuffled["utility"] = lab.groupby("region")["utility"].transform(
        lambda s: rng.permutation(s.to_numpy())
    )
    assert shuffled["region"].tolist() == lab["region"].tolist()
    for region in lab["region"].unique():
        before = lab[lab["region"] == region]["utility"].value_counts().sort_index()
        after = shuffled[shuffled["region"] == region]["utility"].value_counts().sort_index()
        pd.testing.assert_series_equal(before, after)


def test_most_of_the_apparent_utility_spread_is_slicing_noise(results):
    """The headline of this track is a negative one and must stay negative
    unless the numbers change."""
    null = results["track9_utility"]["permutation_null"]
    assert null["null_ratio_mean"] > 1.5, "random labels alone produce a large spread"
    assert null["share_of_variance_real"] < 0.5
    assert null["real_component_std"] < null["observed_std"]


def test_a_real_component_survives_the_null(results, full_run_only):
    """Not everything is noise: the standard-deviation statistic clears the
    null, and the region explains less than random labels would give it."""
    payload = results["track9_utility"]
    null = payload["permutation_null"]
    assert null["exceeds_null"]
    assert null["p_value_std"] <= 0.05
    assert (
        payload["variance_decomposition"]["between_region_share"]
        < null["null_between_region_share_mean"]
    )


def test_raw_spread_comparison_would_have_been_misleading(results):
    """Without the null, utility spread looks bigger than regional spread and
    the obvious conclusion would have been wrong."""
    payload = results["track9_utility"]
    versus = payload["versus_regional"]
    assert payload["spread"]["ratio_max_over_min"] > versus["cross_region_ratio_max_over_min"]
    assert (
        payload["permutation_null"]["null_ratio_mean"]
        > versus["cross_region_ratio_max_over_min"]
    )


def test_worked_example_reports_rank_not_just_a_number(results):
    """A single utility's exposure means nothing without its position among
    peers, given how much of the spread is noise."""
    ex = results["track9_utility"]["worked_example"]
    assert ex["available"]
    assert ex["region"] == "PJM"
    rank, total = ex["rank_in_region"]
    assert 1 <= rank <= total
    assert abs(ex["weighted_inflation"] - ex["region_median_inflation"]) < 0.2


def test_worked_example_is_picked_by_rule_not_by_result(results):
    """The example must be the PJM owner with the most study groups, so nobody
    can choose a utility because its number tells a convenient story."""
    payload = results["track9_utility"]
    pjm = [r for r in payload["table"] if r["region"] == "PJM"]
    largest = max(pjm, key=lambda r: r["n_groups"])
    assert payload["worked_example"]["utility"] == largest["utility"]
    assert payload["worked_example"]["n_groups"] == largest["n_groups"]


def test_variance_decomposition_sums_to_one(results):
    decomp = results["track9_utility"]["variance_decomposition"]
    assert decomp["between_region_share"] + decomp["within_region_share"] == pytest.approx(1.0)
