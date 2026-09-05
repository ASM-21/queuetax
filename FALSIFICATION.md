# Falsification log

Six attacks were run against the headline claims, each a choice a careful
reviewer could have made instead. Three statistical traps were also caught
during the build, two of which had already produced wrong answers before they
were found. Both kinds are recorded, because a repo that only publishes its
successful checks is publishing a habit rather than a result.

Run the attacks: `python -m queuetax.run_all --tracks 8`, output in
`results/track8_falsification.json`.

---

## Attacks

### A. Double the cluster window (12 to 24 months)

**Why.** Track 1's grouping window is arbitrary. If doubling it flips who pays
more, the result belongs to the window rather than to clustering.

**Result.** SURVIVED. The share of projects assigned more under cluster study
moves from 17.0% to 15.7%; the median within-project change stays negative and
gets larger in magnitude (-$2.12M to -$2.75M).

**Separately**, track 1 also runs on the entities that publish real cluster
labels (CAISO, MISO, SPP and others, 51% of their projects labelled). The
simulated window and the real labels disagree by one percentage point, which is
the stronger version of this check: the arbitrary choice was compared against
the thing it stands in for, not just varied.

### B. Socialize upgrades across the provider's whole queue window

**Why.** Track 2 assumes the people who inherit a withdrawn project's share are
the other members of its study group. A tariff can instead spread network
upgrade cost across everything the provider is studying. If the cascade
disappears under that rule, "who pays" was an artifact of narrow grouping.

**Result.** SURVIVED, and got larger: inflation rises from 1.91x to 2.75x under
a committed upgrade, while the re-scoped figure falls from 1.17x to 1.06x.
Wider socialization spreads the same stranded dollars over more payers; it
changes who is billed, not whether the bill exists. The divergence between the
two treatments widens, which strengthens rather than weakens the point that the
treatment of a stranded share is the policy lever.

### C. Move track 3's calibration and evaluation cohorts

**Why.** If readiness only looks useful when fitted on one particular decade
and scored on the next, it is a story about that decade.

**Result.** SURVIVED. Moving the split from 2014/2015 to 2012/2013 gives a
-5.7 point improvement in wasted early capacity against -6.3 at the original
split, with the permutation null at -0.5 points in both. Out-of-sample AUC is
0.65 at the earlier split against 0.62.

### D. Remove the economies of scale (cost exponent 0.7 to 1.0)

**Why.** The 0.7 scaling exponent is why one jointly sized upgrade beats several
separate ones. It is a convention, not a measurement.

**Result.** SURVIVED, WITH A CLAIM RESCOPED. The cascade is barely affected
(1.91x at 0.7, 1.97x at 0.85, 2.04x at 1.0) and track 1's redistribution
direction holds (the share paying more rises from 17.0% to 34.9%, still a
minority). But track 1's system-wide saving collapses from 28.8% to 2.75%.

**Rescoping.** The saving claim is now stated only with its condition attached:
cluster study cuts total spend by 28.8% **given economies of scale in upgrade
sizing**. Without them, cluster study is a redistribution mechanism with almost
no efficiency gain. Every place that number appears in the README and FINDINGS
carries the qualifier, and a test asserts the qualifier's numeric basis.

### E. Push the withdrawal inputs toward the smallest defensible cascade

**Why.** Two inputs drive the cascade: how often projects withdraw and when.
Both were chosen defensibly, so the attack takes the least favourable
defensible version of each, together: the lowest withdrawal rate (counting
still-active mature requests as non-withdrawals) plus withdrawal timing shifted
40% earlier so more departures land before upgrades are scoped.

**Result.** SURVIVED. Inflation falls from 1.91x to 1.46x, which is a large
reduction and still a large cascade. Pushing the other way (timing 50% later)
gives 2.16x, so the plausible range is roughly 1.5x to 2.2x.

### F. Report the cascade as a mean of per-group ratios

**Why.** Not an attack on the model, an attack on the summary. "Average cost
inflation" naturally reads as a mean of ratios.

**Result.** The mean of per-group ratios is 6.58x, 3.6 times the dollar-weighted
figure of 1.91x, because study groups whose survivors held a sliver of the
initial cost produce ratios in the hundreds while carrying almost no dollars.
The headline uses the dollar-weighted figure everywhere. This attack is recorded
so nobody can quote the larger number as though the repo supported it, and a
test asserts the headline never adopts it.

---

## Traps caught during the build

These were not planned attacks. They are errors and near-errors found while
writing the tracks, kept here because each one had a wrong answer attached to it
at some point.

### 1. A null that reproduced the signal it was meant to destroy

Track 3's first circularity check permuted the readiness scores and then drew
withdrawals from the permuted scores. The null therefore had exactly as much
information as the real signal, and it duly showed the same improvement
(-3,660 days against -3,372), which looked like the whole result was circular.
The bug was in the null, not the result: withdrawal probabilities and ordering
scores are separate arguments now, and permuting only the ordering leaves the
null at 0.5 points against the signal's 6.2.

**Lesson kept.** A null that shares a data path with the signal is not a null.
The fix is in `simulate_policy`, which takes `withdraw_prob` and `order_score`
as distinct arguments precisely so they cannot be conflated again.

### 2. A metric whose floor rewarded any reshuffle

With the null fixed, the median time-to-interconnect still improved by 97 days
under a random reordering against 107 under readiness ordering. That is a
property of the statistic: completion time is floored at the study duration, so
any reshuffle censors the projects it helps and lets the projects it hurts run
long. The median is still reported, but it is not the primary metric, and the
results file carries `median_metric_is_unreliable: true` next to it.

**Lesson kept.** Pick the metric that the null cannot move, then check that the
null cannot move it. Early-cycle capacity wasted on projects that never
interconnect passes that test; median completion time does not.

### 3. A restudy penalty that made study cycles take decades

The first queue-service model charged a fixed delay per withdrawn project, which
in a cycle of 400 projects with 300 withdrawals produced 75-year study cycles
and completion times of 33 years. Real restudies batch a cycle's losses into a
few rounds. The penalty now scales with the withdrawn share through a bounded
number of rounds, and completion times land in the 1.5 to 3 year range.

**Lesson kept.** Check the level even when the claim is about a difference. The
difference was roughly right while the level was absurd, and an absurd level is
usually a sign the mechanism is wrong somewhere that will eventually matter.

---

## Held-out check that failed

The cost model was calibrated on Berkeley Lab's published PJM cost statistics
for 2020 onward, deliberately leaving out one published fact: that PJM
complete-project costs roughly doubled from the 2000-2019 era into the 2020s.
The model has no time trend, so if congestion growth alone reproduced the rise,
that would have been evidence the mechanism was right.

It did not. The model produces a 14% **decline** in cost per kW over the same
period, because early projects were larger and more often triggered their own
upgrades against fresh headroom, while later projects arrive in bigger clusters
and share.

This was not fitted away, because fitting the held-out target would have
destroyed the point of holding it out. The consequence is stated in the README
and enforced by the claims guard: QueueTax cannot be used to explain cost
escalation over time. Its tracks compare rules within a cohort, which the failed
check does not invalidate, but any reading of these results as an account of why
interconnection got expensive is unsupported.
