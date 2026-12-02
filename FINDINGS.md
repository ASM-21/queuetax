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

**Checked against a real cluster.** In SPP's DISIS-2024-001, 63.9% of the
cost allocated after Phase 1 belonged to the projects that then withdrew,
against 65.1% stranded here. One cluster, from an analyst's reading of SPP
data, so a validation target rather than proof. An earlier version of this
finding cited Heidari (2026) as independent corroboration of the multiplier;
that paper measures amplification of withdrawals, not cost to survivors, and
the comparison is withdrawn. See [RELATED-WORK.md](RELATED-WORK.md).

**Falsified by.** A tariff that caps a survivor's exposure at its original
share, which is exactly the `sunk_stays` treatment and sets the multiple to 1.0
by construction. Also weakened, though not broken, by correlated withdrawals:
attack (j) takes the multiple to 1.67x at a within-group correlation of 0.4.
Timing bursts fitted to the real ones barely move it (F15).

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

**Worked example.** The example is picked by rule rather than by result: the
PJM transmission owner with the most study groups, which is AEP. It carries 267
study groups and 868 projects in this population, with survivors exposed to
1.75x and 60.8% of scoped cost stranded under a sunk-cost rule. That is eleventh
of sixteen PJM utilities and within 0.03x of the PJM median, which given the
null is the honest reading: indistinguishable from typical.

**Rests on.** Real transmission owner labels for 89.7% of study groups. Loci
where the modal owner holds under half the reported labels are dropped rather
than attributed.

**Reproduce.** `python -m queuetax.run_all --tracks 9` then
`results/track9_utility.json`.

**Falsified by.** Real cost data, which would let utility differences be
measured rather than simulated. Also by a larger minimum group threshold: if the
real component grows as small utilities are excluded, the effect is being
suppressed by noise rather than manufactured by it.

## F12. The Order 2023 withdrawal penalty covers about half the cost it exists to offset, and delivers less

**Claim.** FERC requires withdrawal penalties to be spent inside the same
cluster offsetting the network upgrade cost increases borne by the customers
who stayed. Applying the rule's own tiers to a real queue population, collected
penalties come to 46.9% of the cost shifted onto those customers. The bounds:
23.7% if every withdrawal paid the 5% restudy tier, 94.6% if every one paid 20%.

**Collected is not delivered.** CAISO's 2025 distribution sent 23.4% of its
forfeited funds to still-needed network upgrades and the rest to its
transmission revenue requirement. Routed that way, 11.0% of the shift reaches
the customers who carried it. Order No. 2023's waterfall points the money at
the remaining customers; how much actually arrives is a matter of provider
practice, and both figures are reported.

**What sets the collected figure is who actually signed.** The 20% tier is for
terminating an executed agreement, and tenure past the agreement milestone is
not evidence of one. Correcting for how often each region records the
agreements it had, and using only the regions that record at least half of
them, 12.1% of projects withdrawing after the median milestone had signed.

**This finding has been rescoped three times, and all three are on record.**
It first reported 77.5%, assuming every late withdrawer had signed. It then
reported 45.5%, measuring the signed share as 8.0% by counting missing dates in
poorly recorded regions as unsigned projects. It now reports 46.9% at the
corrected 12.1%, and brackets what remains uncertain: this data release records
far fewer agreement-signers withdrawing than Berkeley Lab's 2026 edition does,
and if withdrawn signers lose their agreement dates more often than others,
coverage could reach 63.7%. No reading the data supports reaches full recovery.
See [FALSIFICATION.md](FALSIFICATION.md).

**Where the bar sits moves the signed share, inside a narrow range.** Trusting
regions that record at least half their agreements is a choice. Lowering the
bar far enough to admit West gives 10.3%; the strictest bar, ERCOT alone,
gives 21.1%. Berkeley Lab's 84% bar keeps ERCOT and MISO and gives 17.5%, at
which coverage is 48.4%. No bar the data allows puts it above a quarter.

**Two provisions bound it further.** Where an upgrade is already committed and
cannot be re-scoped, the shift is five times larger and coverage falls to 9.9%.
The cost-increase exemptions, applied as the actual rules, matter little: PJM's
penalty-free exit at Decision Point III excuses 6.4% of withdrawals and takes
coverage to 45.0%, and Order 2023's own thresholds excuse fewer. Modeling the
exemption as a random quarter of withdrawals instead, as an earlier version
did, drops coverage to 34.9% and overstates its reach roughly fourfold.

**Checked against outcomes.** PJM's Transition Cycle 1 reported underfunded
network upgrades exceeding every forfeited readiness deposit, consistent with
coverage below full recovery. That is a direction check, not a level check: no
provider publishes enough to compute coverage directly.

**Rests on.** The rule as written, mapped in [POLICY.md](POLICY.md), with
materiality applied as stated. The deposit floor and the Order 2023-A cap on
penalty size are not modeled.

**Reproduce.** `python -m queuetax.run_all --tracks 10`; `results/track10_penalty.json`
keys `headline`, `signed_share_measurement`, `signed_share_sweep`,
`destination` and `sensitivities`.

**Falsified by.** Berkeley Lab's 2026 edition, which records agreement dates for
over 90% of MISO, SPP and ERCOT requests and would pin the signed share down.
Real assigned-cost data. Evidence on how often penalties are actually assessed.

## F13. Retracted: the reform's two instruments do not pull against each other

**What was claimed.** That readiness screening, by pushing withdrawals earlier,
moves the remaining withdrawals into cheaper penalty tiers faster than it
shrinks the harm, so that the cost left uncovered rises. It came with a
recommended fix: raise the restudy tier from 5% to 10%.

**What is true.** With phase assigned by who actually signed rather than by
tenure alone, pulling withdrawal timing forward by 40% cuts the cost shift by
27.6% and cuts the cost left uncovered by 18.6%. The two instruments
cooperate, and they do at every signed share the data can support, up to the
63.7% external-anchor bound; they conflict only if essentially every late
withdrawer had signed. The restudy tier as written already leaves an
earlier withdrawal distribution no worse off than today's, so the recommended
fix addressed a problem that does not exist.

**Why it looked otherwise.** The conflict depended on a large share of
withdrawals sitting in the 20% tier, so that moving them earlier cost a lot of
penalty. Only about 8% of long-tenure withdrawers had signed, so most were
never in that tier and moving them earlier costs little. The finding was an
artifact of the same unchecked assumption that inflated F12.

**Kept here, numbered, and not deleted,** because a retraction that disappears
is indistinguishable from a finding that never existed. The instrument
interaction is still computed and reported in `results/track10_penalty.json`
under `instrument_interaction`, and a test fails if it ever reports conflict
again without this section being revisited.

## F14. The harm the penalty prices does not escalate, but the penalty does

**Claim.** Order No. 2023 prices a withdrawal by the phase it reached: 5%
during cluster restudy, 10% during the facilities study, 20% for abandoning an
executed agreement. Asking instead what each withdrawal actually costs the
customers who stayed, as a share of its own assigned network upgrade cost,
gives 20.9%, 21.2% and 20.9% for the same three phases. The harm escalates by
1.013x across phases; the schedule escalates fourfold. A flat rate near 21%
would recover the shift in full, and is checked to: applied to every
post-scoping withdrawal under the rule's materiality test, it recovers the
shift to within half a percent.

**What survived a correction, and what did not.** An earlier version of this
finding put the flat rate near 10%. The flatness was right. The level was not:
harm rates had been averaged over every simulated draw, including the roughly
two thirds in which a withdrawal shifted no cost and the rule would collect
nothing. Restricted to the draws where the rule actually collects, which is
what coverage is measured over, the rate is about 21%. The same correction
removed a claimed agreement between this result and F13's, which turned out to
be two errors landing on the same number.

**Method and its caveat.** Each withdrawal's harm is its marginal contribution:
what the remaining customers pay, against what they would have paid had that
one project stayed. Marginal contributions do not sum to the total shift
because withdrawals interact, over-counting it by 1.43x, so rates are divided
by that factor.

**Rests on.** The same simulation as F12 and the same modeled dollars. The
flatness is the finding, and the most robust result in this track: it survives
the phase correction, the materiality correction, and a 43% change in the cost
level (see `results/anchor_sensitivity.json`). The level depends on the cost
model and would move with real data.

**Reproduce.** `results/track10_penalty.json`, key `harm_keyed_schedule`.

**Falsified by.** Real assigned-cost data. A mechanism that makes late
withdrawals genuinely more damaging than early ones in a way this model omits,
such as construction commitments that cannot be unwound, which is the
committed-upgrade case where coverage is worst.

## F15. Withdrawals arrive in bursts, and bursts widen the cascade's range without raising its top

**Claim.** Real withdrawals are far burstier than independent timing allows:
computed on the same projects, the monthly dispersion of withdrawal dates is
75.9 in PJM against 12.1 from the headline model. One parameter per region, the
share of withdrawing projects that leave on their study cohort's shared
calendar date, reproduces each region's dispersion with 53% of PJM's
withdrawals synchronized, 49% of MISO's, 44% of CAISO's, 29% of ISO-NE's and
none of ERCOT's. Rerunning the cascade with those shares answers the question
ROADMAP item 3.8 registered before the run: does the 95th-percentile stranded
share rise by more than ten points? It does not, anywhere. The system's moves
0.2 points down, and the largest regional rise is 1.5 points.

**What bursts do instead.** They widen the range, mostly downward. MISO's band
from the 5th to the 95th percentile of draws is 1.74 times as wide, and the
dollar-weighted chance that a study group's bill strands nothing at all rises
by 2.6 points. Synchronized timing moves a whole cohort to one side of its
scoping date. A cohort that leaves together before its upgrade is written down
strands nothing. One that leaves together after it strands everything, but
small groups were already at that ceiling: a study group's own 95th percentile
is about 99% under either model, which is also why that statistic cannot carry
the comparison. The extra variance lands where there is room for it. How many
projects leave after scoping does not change, by construction, and the
headline moves 1.3%.

**ERCOT is the control the data provided.** ERCOT studies requests
individually rather than in clusters with shared decision points, and it is the
only region whose withdrawals need no synchronization at all to match their
dispersion. That is what decision points as the mechanism would predict, from
one control region rather than a test.

**Rests on.** Real request dates, and real withdrawal dates for the 91% to 100%
of ISO withdrawals that carry one; a cohort defined as one queue operator's
requests in one 12-month window; and up to 15 days either side of each shared
date. The burst share is fitted to one statistic per region, which makes this a
calibration, not a validation: matching the dispersion is the construction, and
what is tested is its consequence for the cascade. Regions with under half their
withdrawals dated (West, Southeast) or none (NYISO, SPP) run at the fitted
regions' median of 0.44; holding them independent instead shrinks every effect.

**Reproduce.** `results/track2_cascade.json`, key `withdrawal_bursts`;
`figures/fig9_track2_bursts.png`.

**Falsified by.** Burst dates tied to the study calendar. Here a cohort's
shared date is drawn from the observed tenure distribution, independently of
when its costs are scoped. Order No. 2023 places decision points directly after
study results, so real bursts may fall systematically after scoping. That would
raise the level of post-scope withdrawal, which this experiment holds fixed on
purpose, and would make bursts harmful rather than merely noisy. Cohort study
calendars from ISO reports would settle it; see ROADMAP item 6.

## Cross-track thread

The same structural fact drives four of these findings: **an interconnection
cost is a shared, lumpy asset assigned to a moving population.** Every result
here follows from the mismatch between those two things. Clustering changes who
is in the pool (F3), withdrawal changes the pool after the bill is written (F1,
F2), depth changes how exposed each member is to the others leaving (F2),
regional variation is mostly variation in how fast the pool empties (F4), and
the technology gradient is a gradient in who shares pools with whom (F5). The
allocation rule matters far less than the population dynamics it is applied to,
which is the same shape of conclusion as [gatingfactor](https://github.com/ASM-21/gatingfactor)'s finding that locational
facts dominate control sophistication.

F12 and F14 carry that thread into the policy. The harm a withdrawal causes is
a property of the population it leaves behind, not of how far the withdrawing
project got, so it is flat across phases while the penalty escalates fourfold.
The penalty is under-sized rather than mis-shaped in any way that fights the
rest of the reform: F13, which claimed it did, was an artifact and is
retracted.

F11 marks the boundary of the thread. Exposure is a property of how fast a
queue empties and of who happens to share your upgrade, not of whose territory
you are in: the transmission owner sitting between the region and the study
group carries little independent signal once the noise from fine slicing is
subtracted.
