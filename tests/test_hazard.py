"""Withdrawal hazard tests.

The estimates here are the only place real behaviour enters the cascade, so
the guards are about not overstating what the data supports: probability comes
from complete status information, timing comes from a subsample that is
missing by region rather than at random.
"""

from __future__ import annotations

import numpy as np
import pytest

from queuetax.shared import hazard


def test_withdrawal_probability_uses_mature_cohorts(full_frame):
    mature = hazard.withdrawal_probability(full_frame, mature_through=2018)
    recent = hazard.withdrawal_probability(full_frame, mature_through=2024)
    assert 0.7 < mature < 0.9
    # Including recent cohorts OVERSTATES withdrawal on this denominator, in
    # the opposite direction to the intuition. Among requests that have already
    # resolved, recent cohorts resolve almost entirely by withdrawal, because
    # completing takes years and those projects are still active. Conditioning
    # on resolution without a maturity cut therefore imports that bias.
    assert recent > mature


def test_withdrawal_probability_by_region_covers_every_region(full_frame):
    by_region = hazard.withdrawal_probability(full_frame, by=["region"])
    assert len(by_region) == 9
    assert by_region.between(0.4, 0.95).all()
    assert by_region["ERCOT"] < by_region["CAISO"]


def test_dated_subsample_is_missing_by_region_not_at_random(full_frame):
    bias = hazard.dated_subsample_bias(full_frame)
    assert 0.4 < bias["dated_share"] < 0.6
    # A total variation distance this large means the regions that report
    # dates are almost a different population from those that do not.
    assert bias["region_mix_tvd"] > 0.5


def test_region_samplers_flag_the_regions_that_borrow(full_frame):
    samplers, borrowed = hazard.region_tenure_samplers(full_frame)
    assert set(samplers) == set(full_frame["region"].unique())
    assert {"NYISO", "SPP"}.issubset(borrowed)
    assert not {"PJM", "CAISO", "ERCOT", "MISO", "ISO-NE"} & borrowed


def test_borrowed_regions_share_the_pooled_distribution(full_frame):
    samplers, borrowed = hazard.region_tenure_samplers(full_frame)
    pooled = samplers["NYISO"]
    assert np.array_equal(pooled.values, samplers["SPP"].values)
    assert not np.array_equal(pooled.values, samplers["PJM"].values)


def test_tenure_sampler_is_reproducible_and_shiftable(full_frame):
    values = hazard.withdrawal_tenure_days(full_frame)
    s = hazard.TenureSampler(values)
    a = s.sample(50, np.random.default_rng(0))
    b = s.sample(50, np.random.default_rng(0))
    assert np.array_equal(a, b)
    late = hazard.TenureSampler(values, shift=1.5)
    assert late.median == pytest.approx(s.median * 1.5)


def test_empty_tenure_sampler_refuses_to_be_built():
    with pytest.raises(ValueError):
        hazard.TenureSampler(np.array([]))


def test_scope_day_quantile_falls_as_scoping_gets_later(full_frame):
    s = hazard.TenureSampler(hazard.withdrawal_tenure_days(full_frame))
    early = hazard.scope_day_quantile(s, 365)
    late = hazard.scope_day_quantile(s, 1095)
    assert 0.4 < early < 0.8
    assert late < early


def test_withdrawal_hazard_is_not_flat_over_tenure(full_frame):
    """A constant-rate approximation would misplace withdrawals in time, which
    is what decides how many land after an upgrade is scoped."""
    km = hazard.kaplan_meier_withdrawal(full_frame)
    surv = km.set_index("tenure_days")["survival"]
    first_year = 1 - surv[surv.index <= 365].iloc[-1]
    fourth_year = surv[surv.index <= 1095].iloc[-1] - surv[surv.index <= 1460].iloc[-1]
    assert first_year > fourth_year * 1.5


def test_kaplan_meier_curve_is_monotone(full_frame):
    km = hazard.kaplan_meier_withdrawal(full_frame)
    assert km["survival"].is_monotonic_decreasing
    assert km["cumulative_withdrawal_hazard"].is_monotonic_increasing
