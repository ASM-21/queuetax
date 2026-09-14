# Findings

Each finding below states what it rests on, how to reproduce it, and what would
falsify it. Every dollar figure is modeled (see the substitution notice in
`queuetax/shared/costgen.py`); every population, capacity, technology, date and
status is real, from Berkeley Lab's "Queued Up" 2025 release.

Read every multiple as dollar-weighted: total paid by surviving projects over
total originally assigned to them. Means of per-group ratios run three to four
times higher and are reported only in FALSIFICATION.md.

---

## F1. Survivors pay 1.91x their original assignment when the upgrade is committed

**Claim.** When study-group members withdraw after an upgrade has been scoped,
the surviving projects' bill rises to 1.91x what they were first assigned if
the upgrade proceeds at its original size, and 1.17x if the upgrade is re-scoped
to what the survivors still need. Under a rule where survivors simply keep their
original shares, 65.1% of scoped upgrade cost is stranded and falls on whoever
funds the transmission owner. The finding speaks for 71.1% of the system's
upgrade dollars: study groups of one have no cascade by construction.

**Precision.** Sampling is not the uncertainty here. The seed-to-seed spread of
0.46% is two orders of magnitude below the parameter effects. The uncertainty
lives in when an upgrade cost becomes firm, which is anchored to the observed
792-day median from request to interconnection agreement: across the whole
window the multiple runs 2.14x at one year, 1.91x at the 547-day working
assumption, and 1.67x at the observed agreement median. Quote it as a range.

**Rests on.** Real withdrawal probability from status on mature cohorts, real
withdrawal timing where reported, real study-group membership, real agreement
dates for the scoping anchor, modeled dollars.

**Reproduce.** `python -m queuetax.run_all --tracks 2` then
`results/track2_cascade.json`, key `headline.weighted_inflation_follows_upgrade`.

**Falsified by.** Evidence that upgrade costs firm up much later than the
agreement median, which would push the multiple below the 1.48x floor of the
tested window; evidence that transmission providers routinely re-scope rather
than build committed upgrades, which would make 1.17x the operative number; or a
shared constraint narrow enough that the finding covers little of the system,
which attack (i) puts at 33.8% of upgrade dollars at point-of-interconnection
scale rather than 71.1%.

## F2. The cascade grows with queue depth, from 1.36x to 3.02x

**Claim.** Cost inflation for survivors rises monotonically with the number of
projects sharing an upgrade: 1.36x in groups of two, 2.23x in groups of five to
nine, and 3.02x in groups of twenty or more. Sharing an upgrade with more
projects is not risk pooling; it is exposure.

**Rests on.** Real group sizes; the same simulation as F1.

**Reproduce.** `results/track2_cascade.json`, key `by_queue_depth`.

**Corroborated independently.** Heidari (2026, arXiv:2609.10455) models the
same cascade as network contagion on a stylized network and reports 1.0 to 1.5x
amplification at average degree 3 to 10, against this repo's 1.36x to 2.23x for
groups of two to nine. That paper's phase transition to 8.7x at degree 20 does
not appear here, and its own caveat explains why: the instability is a boundary
condition that disappears under pro-rata redistribution, which is the rule this
repo uses. See [RELATED-WORK.md](RELATED-WORK.md).

**Falsified by.** A tariff that caps a survivor's exposure at its original
share, which is exactly the `sunk_stays` treatment and sets the multiple to 1.0
by construction. Also weakened, though not broken, by correlated withdrawals:
attack (j) takes the multiple to 1.67x at a within-group correlation of 0.4.

## F3. Cluster study reassigns cost off 72.5% of projects and onto 17.0%

**Claim.** Studied as clusters rather than serially, 72.5% of projects are
assigned less and 17.0% are assigned more, with the rest unchanged (Wilcoxon
signed-rank, p < 0.001, n = 29,076 moved). The change is one of shape: the 25th
percentile assignment rises from $7.5/kW to $13.1/kW while the 99th percentile
falls from $4,952/kW to $3,300/kW. Cluster study also cuts total upgrade spend
by 28.8% and cuts the number of separate upgrades from 25,535 to 11,574.

**Rests on.** Real queue order and locations; the 12-month cluster window, which
is a modeling choice checked against published cluster labels (they disagree by
one percentage point).

**Reproduce.** `python -m queuetax.run_all --tracks 1` then
`results/track1_cluster_vs_serial.json`.

**Falsified by.** The saving already is, in effect: the held-out validation
scorecard says the model's economies of scale are steeper than the published
size gradient, which is why the number is quoted as a range with the low end
favoured. The redistribution direction survives every exponent tested, a doubled
cluster window, all three allocation rules, and a comparison against real
published cluster labels.

## F4. The cascade appears in all nine regions, and PJM is sixth of nine

**Claim.** Dollar-weighted inflation ranges from 1.58x in ERCOT to 2.24x across
the nine regions, a spread of 1.42x, with PJM sixth. The regional pattern is
mostly one variable: it correlates with the regional withdrawal rate at
r = 0.74 (p = 0.02), and adding mean study-group size brings a two-variable fit
to R² = 0.92.

**Rests on.** Real per-region withdrawal rates. Four regions (NYISO, SPP, West,
Southeast) borrow a pooled withdrawal-timing distribution because they report
essentially no withdrawal dates; they are flagged in the table and figure. The
five regions with measured timing span 1.58x to 2.21x, so the conclusion does
not depend on the borrowed four.

**Reproduce.** `results/track6_regional.json`, keys `table` and `generality`.

**Falsified by.** Real withdrawal timing for the borrowed regions that differs
sharply from the pooled distribution; a region with inflation at or below 1.0.

## F5. A technology-neutral rule is not a technology-neutral outcome

**Claim.** Switching allocation rules inside a cluster changes almost nothing
(joint F-test on technology, p = 0.37). Switching regimes, from serial
participant funding to cluster postage stamping, is not neutral: it moves a
spread of $257/kW across technologies (F = 6.2, p < 0.001, errors clustered by
locus), worth about $138/kW to solar and $93/kW to solar-plus-storage while
leaving gas roughly where it was.

**Rests on.** Real technology tags, real siting, real cluster composition. The
cost model contains no technology term, which is enforced by a permutation test,
so this gradient is produced by where technologies actually site and who they
share study groups with.

**Reproduce.** `python -m queuetax.run_all --tracks 4` then
`results/track4_technology.json`, key `regime_interaction_test`.

**Falsified by.** Real cost data showing that technology-specific upgrade
footprints dominate siting and clustering effects, which would put the gradient
in the cost model rather than in the allocation regime.

## F6. Within a saturated locus, cost causation and postage stamping are the same arithmetic

**Claim.** Once a locus has no free headroom, every member of a study group sits
entirely above the capacity limit, so "pay for the capacity you pushed past the
limit" and "pay pro rata by capacity" produce identical bills. The rules only
diverge for the one group that straddles the threshold.

**Rests on.** The structure of the allocation engine, pinned by a unit test
rather than by a simulation.

**Reproduce.** `pytest tests/test_cost_model.py -k saturated`.

**Falsified by.** Nothing empirical; this is a property of the model. It matters
because it explains why the within-cluster half of F5 is null, and it predicts
that tariff fights over cost causation inside a cluster are fights about the
marginal group, not about the general case.

## F7. A request-time readiness screen removes 6.2 points of wasted study capacity

**Claim.** Public information available at request time (capacity, technology,
region, cohort) predicts eventual withdrawal with an AUC of 0.62 on a later
cohort it was not fitted on. Ordering admissions on that signal cuts the share
of early study capacity spent on projects that never interconnect from 78.1% to
71.8%, a 6.2 percentage points of early study capacity improvement, and reduces
restudy delay by 32 days per completed project. A permutation null moves the
same metric by 0.5 points, so the improvement belongs to the signal rather than
to the reshuffling.

**Rests on.** A synthetic policy counterfactual: a stated queue-service model,
not observed post-reform outcomes. Order 2023 made this change in 2023 and the
outcome data does not exist yet. The model's study duration is no longer
invented: it is solved against the observed median of 1,310 days from request to
commercial operation for the same cohort, and a test pins the primary metric
as unchanged by that calibration, so the anchoring fixes the level without
touching the result.

**Reproduce.** `python -m queuetax.run_all --tracks 3` then
`results/track3_readiness.json`.

**Falsified by.** Real readiness signals (site control, deposits) that carry
much more information than public request-time data, which would make this a
floor rather than an estimate. Also by post-reform data once cohorts mature.

## F8. Modeled cost does not predict real withdrawal, and the required coupling is large

**Claim.** In a Cox model on real queue tenure, modeled assigned cost carries a
hazard ratio of 0.99 per doubling (95% CI 0.987 to 1.001). That is the intended
result: it confirms the cost model carries no outcome information, and it means
tracks 1, 2, 4 and 6 are not measuring a smuggled assumption. Reproducing
Berkeley Lab's published eight-fold network cost gap between withdrawn and
completed PJM projects would require an odds ratio of 1.69 per doubling of
assigned cost; congestion and exposure alone reproduce only 2.5% of that gap.

**Rests on.** Real tenure and status for the five regions that report withdrawal
dates. The implied coupling is an inversion of a published aggregate, not a
measurement, and it is an upper bound to the extent that other things
(financing, offtake, developer quality) also separate the two groups.

**Reproduce.** `python -m queuetax.run_all --tracks 5` then
`results/track5_cost_hazard.json`.

**Falsified by.** Project-level cost data, which would replace the inversion
with a direct estimate. This is the top item on the roadmap.

## F9. Real withdrawal hazard is front-loaded, and half of withdrawals go undated

**Claim.** Withdrawal risk peaks early in queue tenure rather than being spread
evenly across it, and only 50.8% of withdrawn projects report a withdrawal date.
Date reporting is missing by region, not at random: five regions report over
90%, NYISO and SPP report none. Classifying outcomes from dates rather than
status would understate withdrawal roughly two-fold.

**Rests on.** Real LBNL records only. No modeling.

**Reproduce.** `python -m queuetax.run_all --tracks 0` then
`results/track0_data.json`, plus `pytest tests/test_hazard.py`.

**Falsified by.** A later LBNL release that fills in the missing dates, which
would let track 2 drop its borrowed-timing assumption for four regions.

---

## F10. The cascade is insensitive to the model's least-anchored parameter

**Claim.** Locus starting headroom has no empirical anchor anywhere in this
repo. Halving and doubling it moves the cascade by under 2% (1.91x to 1.95x),
though it does move how much of the system the finding covers (68.9% to 74.0%
of upgrade dollars). The result is a statement about withdrawal dynamics, not
about a guess at spare capacity.

**Rests on.** Attack (h) in the falsification harness.

**Reproduce.** `results/track8_falsification.json`, key
`attacks.h_locus_headroom.table`.

**Falsified by.** Nothing plausible; this is reported because the parameter
looked dangerous and turned out not to be, which is worth knowing before
someone spends effort estimating it.

## F11. Utility-level exposure is mostly a slicing artifact

**Claim.** Cost allocation rules are set at the balancing authority level, so it
is worth asking whether that is the right resolution. Exposure by transmission
owner spans 1.93x across 65 utilities with at least 20 study groups each, wider
than the 1.42x spread across the nine regions, which invites the conclusion that
the regional framing is too coarse. It does not survive its null. Shuffling
utility labels within each region produces a spread of 1.71x on average and
1.89x at the 95th percentile, so most of the apparent variation is what any fine
slicing of a population produces. The real component is 24.3% of the variance.

**What is nonetheless real.** The observed spread does clear the null (p = 0.02
on the standard deviation), and the region explains 23.3% of utility-level
variance against 42.0% under random labels, so utilities do differ, by roughly a
quarter of what the raw numbers suggest.

**Worked example.** PPL Electric Utilities carries 98 study groups and 349
projects in this population, with survivors exposed to 1.80x and 60.5% of scoped
cost stranded under a sunk-cost rule. That is seventh of sixteen PJM utilities
and within 0.03x of the PJM median, which given the null is the honest reading:
indistinguishable from typical.

**Rests on.** Real transmission owner labels for 89.7% of study groups. Loci
where the modal owner holds under half the reported labels are dropped rather
than attributed.

**Reproduce.** `python -m queuetax.run_all --tracks 9` then
`results/track9_utility.json`.

**Falsified by.** Real cost data, which would let utility differences be
measured rather than simulated. Also by a larger minimum group threshold: if the
real component grows as small utilities are excluded, the effect is being
suppressed by noise rather than manufactured by it.

## F12. The Order 2023 withdrawal penalty covers 77% of the cost it exists to offset

**Claim.** FERC requires withdrawal penalties to be spent inside the same
cluster offsetting the network upgrade cost increases borne by the customers
who stayed. Applying the rule's own tiers to a real queue population, collected
penalties come to 77.5% of the cost shifted onto those customers.

**The number is carried by one tier.** If every withdrawal paid the 5%
restudy-phase rate, coverage would be 23.7%; if every one paid the 20% rate for
abandoning an executed agreement, 94.6%. The schedule is sized for projects
that fail late, and the observed withdrawal hazard is front-loaded.

**Two provisions bound it.** Where an upgrade is already committed and cannot
be re-scoped, the shift is five times larger and coverage falls to 16.3%. The
penalty exemption would also bite if it were broad, since it would excuse
exactly the projects most likely to be leaving: exempting a quarter of
withdrawals takes coverage to 57.8%. An earlier version of this file presented
that as a live threat. It is not. Order No. 2023-A declined to allow
penalty-free withdrawal for customers receiving network upgrade cost estimates
above a threshold and declined to include network upgrade costs in the
exemption calculation, and MISO struck its own equivalent provision, which had
allowed penalty-free exit on a cost increase above 50% and $20,000/MW. Read the
exemption row as an upper bound on a provision the Commission has narrowed.

**Rests on.** The rule as written, mapped construct by construct in
[POLICY.md](POLICY.md), including the materiality test, which is applied as
stated: a penalty is collected only where that draw actually shifted cost. The
deposit floor and the Order 2023-A cap on penalty size are not modeled and
would push the answer in opposite directions.

**Reproduce.** `python -m queuetax.run_all --tracks 10` then
`results/track10_penalty.json`.

**Falsified by.** Real assigned-cost data, which would replace the modeled
denominator. Also by evidence on how often providers actually assess penalties,
which the model assumes is always.

## F13. The reform's two instruments pull against each other

**Claim.** Order No. 2023 tightened readiness requirements and introduced
withdrawal penalties. Both aim at the same harm, and they act on the same
variable: when a project leaves. Pulling withdrawal timing forward by 40% cuts
the cost shift by 27.6%, because a project that leaves before its cluster's
upgrade is scoped costs nobody anything. But the penalty schedule escalates
with phase, so the same change moves the remaining withdrawals into cheaper
tiers, cutting coverage by 18.8% and raising the cost left uncovered by 17.3%.

**What that means, and does not.** It does not mean late withdrawals are
desirable. It means the penalty schedule escalates faster than the harm does,
so the residual borne by remaining customers grows when screening works. The
two instruments need to be designed against each other, not separately.

**The correction is small.** Raising the restudy-phase tier from 5% to 10%
leaves an earlier withdrawal distribution no worse off than today's. At 30% the
shift is fully covered. Reported as a bracket from a coarse sweep, since the
dollars underneath are modeled.

**Rests on.** The same simulation as F12, with the observed withdrawal-timing
distribution scaled. The direction is a property of a schedule that escalates
with phase and would survive any cost model; the magnitudes are not.

**Reproduce.** `results/track10_penalty.json`, keys `timing_frontier`,
`instrument_interaction` and `timing_neutral_early_tier`.

**Falsified by.** A penalty schedule keyed to harm rather than phase, which
would break the mechanism entirely. Also by evidence that readiness deposits do
not in fact move withdrawal timing, in which case the interaction is moot.

## F14. The harm the penalty prices does not escalate, but the penalty does

**Claim.** Order No. 2023 prices a withdrawal by the phase it reached: 5%
during cluster restudy, 10% during the facilities study, 20% for abandoning an
executed agreement. Asking instead what each withdrawal actually costs the
customers who stayed, as a share of its own assigned network upgrade cost,
gives 9.7%, 9.6% and 9.8% for the same three phases. The harm escalates by
1.03x across phases. The schedule escalates by 4.00x.

**Why the total still comes out close.** F12 finds 77.5% coverage because the
top tier over-collects by roughly as much as the bottom tier under-collects.
The schedule is approximately right in aggregate and wrong project by project,
which is the failure mode that only shows up when the mix of projects changes.

**Two routes, one number.** The harm-keyed rate near 10% is arrived at
independently of the F13 result that raising the restudy tier from 5% to 10%
makes an earlier withdrawal distribution no worse than today's. One comes from
attributing damage, the other from solving for timing neutrality.

**Method and its caveat.** Each withdrawal's harm is its marginal contribution:
what the remaining customers pay, against what they would have paid had that
one project stayed. Marginal contributions do not sum to the total shift
because withdrawals interact, and here they over-count it by 1.43x. Rates are
divided by that factor so a flat schedule set at them would collect the shift
exactly rather than over-recover. The un-normalized marginal rates are near 14%
and are reported alongside.

**Rests on.** The same simulation as F12 and the same modeled dollars. The
flatness is the finding, not the level: a different cost model would move 10%
but would not obviously produce escalation where there is none, since the
assigned cost a penalty is charged on already scales with the project.

**Reproduce.** `results/track10_penalty.json`, key `harm_keyed_schedule`.

**Falsified by.** Real assigned-cost data. Also by a mechanism that makes late
withdrawals genuinely more damaging than early ones in a way this model omits,
such as construction commitments that cannot be unwound, which is exactly the
committed-upgrade case where coverage is worst.

## Cross-track thread

The same structural fact drives four of these findings: **an interconnection
cost is a shared, lumpy asset assigned to a moving population.** Every result
here follows from the mismatch between those two things. Clustering changes who
is in the pool (F3), withdrawal changes the pool after the bill is written (F1,
F2), depth changes how exposed each member is to the others leaving (F2),
regional variation is mostly variation in how fast the pool empties (F4), and
the technology gradient is a gradient in who shares pools with whom (F5). The
allocation rule matters far less than the population dynamics it is applied to,
which is the same shape of conclusion as grid-lab's finding that locational
facts dominate control sophistication.

F12, F13 and F14 carry that thread into the policy. If exposure is a property of
population dynamics rather than of allocation rules, then an instrument that
prices withdrawal by the PHASE a project reached, rather than by the harm it
caused, will be mis-calibrated whenever those dynamics shift. That is not a
hypothetical: shifting them is precisely what the other half of the same reform
is trying to do. The withdrawal penalty and the readiness requirements were
designed as complements and behave as substitutes. F14 gives the reason in one
line: the instrument escalates fourfold across phases while the harm it prices
is flat to within 3%.

F11 marks the boundary of the thread. Exposure is a property of how fast a
queue empties and of who happens to share your upgrade, not of whose territory
you are in: the transmission owner sitting between the region and the study
group carries little independent signal once the noise from fine slicing is
subtracted.
