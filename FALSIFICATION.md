# Falsification log

Ten attacks were run against the headline claims, each a choice a careful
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

**Result.** SURVIVED, WITH A CLAIM RESCOPED TWICE. The cascade is barely
affected (1.91x at 0.7, 1.97x at 0.85, 1.99x at 0.90, 2.04x at 1.0) and track
1's redistribution direction holds at every exponent (the share paying more
rises from 17.0% to 34.9%, a minority throughout). The system-wide saving does
not hold: it runs 28.8%, 17.0%, 12.5% and 2.75% on a linear cost curve across
the same sweep.

**A caveat on this sweep's numbers.** It varies the exponent without refitting
the cost level, so it moves the gradient and the level together. That is the
right question for "what if the curve is simply wrong" and the wrong one for
pricing a specific alternative exponent, which is what
`tools/exponent_robustness.py` does instead, refitting the level at each
exponent. The saving at 0.90 is 12.5% here and 15.3% there, and the second
number is the one quoted in the README and FINDINGS.

**First rescoping.** The saving was restated with its condition attached rather
than as a bare number.

**Second rescoping, after the held-out scorecard.** The condition turned out to
be checkable. Berkeley Lab publishes solar network upgrade cost against project
size, roughly $300/kW under 25 MW against $200/kW above 400 MW. The model's own
gradient is 0.41 against that published 0.67, so its economies of scale are
steeper than the data supports, and the published gradient implies an exponent
near 0.90. The saving is therefore now quoted as a range with the low end
favoured: 12.5% at the implied exponent rather than 28.8% at the convention.
This was found by looking for published facts the model had not been fitted to,
which is the entire reason the scorecard exists.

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

### G. Scope upgrades at the observed interconnection agreement date

**Why.** Track 2 counts only withdrawals that land after an upgrade cost is
written down, so the later that moment sits, the smaller the cascade. The
original 547-day placement was asserted. It is now measured against LBNL's
reported interconnection agreement dates (median 792 days from request, n =
1,837 across five regions), which is the latest defensible placement, since the
cost estimate that drives withdrawal decisions arrives before the agreement.

**Result.** SURVIVED, and this is now the headline's stated uncertainty. Across
the window the multiple runs 2.14x at one year, 1.91x at 547 days, 1.68x at the
agreement median and 1.48x at three years. The headline is quoted as a range
because of this attack rather than as the point estimate it used to be.

### H. Halve and double the locus starting headroom

**Why.** Headroom is the least anchored number in the cost model. Nothing in
the data constrains it.

**Result.** SURVIVED, decisively. The cascade moves from 1.91x to between 1.91x
and 1.95x across a fourfold range of headroom. What does move is coverage: the
share of upgrade dollars in multi-member groups runs 68.9% to 74.0%. The
parameter that looked most dangerous turned out to matter least.

### I. Narrow the shared constraint to individual points of interconnection

**Why.** A study area of provider-plus-county is a proxy for "shares a
constraint". If the real electrical locus is narrower, fewer projects share an
upgrade.

**Result.** SURVIVED, WITH A SCOPING CAVEAT ADDED. The cascade itself barely
moves (1.92x to 1.67x), but the share of upgrade dollars it speaks for collapses
from 71.1% to 33.8%. The size of the effect is robust to the locus definition;
how much of the system it touches is not, and the README and FINDINGS now say
both numbers rather than only the larger one.

### The track that was built expecting the opposite

Track 9 was written to test whether the balancing authority is too coarse a unit
for exposure, and the raw numbers said yes: 1.93x between the widest and
narrowest of 65 transmission owners, against 1.42x across the nine regions. The
obvious writeup was ready.

The permutation null, which shuffles utility labels within each region and
keeps everything else, produces 1.71x on its own, and 1.89x at its 95th
percentile. Three quarters of the apparent variance is what fine slicing does to
any population. The finding was rewritten as the null it is, with the real
component (24.3% of variance) stated separately from the raw spread.

Worth noting what would have happened without the null: a plausible, wrong claim
that cost exposure is a utility-level phenomenon, supported by a real number
computed correctly from real labels.

---

## The held-out scorecard

Only two numbers were used to calibrate the cost model. Four other published
aggregates are checked in `results/validation.json`, and they are checked
precisely because failing them is informative:

| check | model | published | verdict |
|---|---|---|---|
| network share of total cost | 89.5% | 70-85% | fail, too network-heavy |
| point-of-interconnection cost, 75th pct | $24/kW | typically under $50/kW | pass |
| project-size gradient, >400 MW over <25 MW | 0.41 | about 0.67 | fail, too steep |
| PJM cost over SPP cost | 1.29 | above 1 | pass |

Neither failure was fixed by re-fitting, because a target that gets adjusted
until it passes is not a check. The network-share miss does not touch any
allocation result: direct-assignment cost is charged identically under every
rule and methodology, so it cancels out of every comparison in the repo. The
size-gradient miss does have a consequence, and it took a claim down with it,
as attack (d) above records.

Two published facts are declared untestable rather than skipped. Anything
conditioned on project status cannot be checked against a cost model that is
blind to outcomes by design, and the cost escalation check was held out during
calibration and failed outright.

## The guard caught the author

While the docs for these three attacks were being written, `check_claims.py`
rejected this sentence from FINDINGS.md:

> a test proves the primary metric is unchanged by that calibration

The verb is on the forbidden-phrase list, because a test pins a result on the
data it was run against; it does not prove anything. That is the guard doing
exactly the job it was written for, on the person who wrote it, in the same
session. The sentence now says the test pins the result.

Writing this section then tripped the guard a second time, because quoting the
rejected sentence put the banned word back into the documents. The blockquote
above is the intended escape hatch: quoted and scoped lines are exempt, plain
assertions are not. Both catches are left on the record rather than tidied
away, since a guard nobody has watched bite is a guard nobody should trust.

### J. Let withdrawals cluster instead of arriving independently

**Why.** Not a hypothetical this time. Heidari (2026, arXiv:2609.10455) shows
on the same LBNL dataset that withdrawals are temporally clustered, dispersion
indices 5.0 to 102.4, and concentrated within technology categories in every
region tested. Track 2 drew withdrawals independently, which was not a
considered choice but an unexamined default, and the evidence says it is wrong.

**Result.** SURVIVED, at a lower value. Imposing within-group correlation
through a Gaussian copula, which leaves every measured marginal withdrawal rate
exactly unchanged, moves the cascade from 1.92x to 1.80x at a correlation of
0.2 and 1.67x at 0.4. The stranded share barely moves.

**The direction is the interesting part.** Clustering makes the survivor
cascade smaller, not larger, because it produces more groups where everyone
leaves, and a group with no survivors strands its cost rather than shifting it.
The burden does not vanish; it moves from the developers who stayed to whoever
absorbs a stranded upgrade. Independence is now a swept parameter rather than a
silent assumption.

---

## Close-out audit

Everything above was written before the repo was checked as a stranger would
check it. That audit regenerated every result file from scratch and then built
a clean virtual environment, installed from PyPI, fetched the data through the
documented path and ran the whole thing.

**What held.** Every result file reproduced with zero drift, including the nine
falsification attacks. The deterministic tracks came out bit-identical under
different numpy, scipy and scikit-learn versions, Cox model and signed-rank
test included. No dead modules, no broken document links, no missing figures.

**Three defects, all the same shape.** Each one was a place where the fast path
and the verified path had quietly diverged:

1. **The documented CI would have failed.** It ran the pipeline with reduced
   Monte Carlo draws and then verified exact published figures against those
   results, which produced nine drifted claims. The pipeline now records the
   mode it ran in, `check_claims` refuses a reduced-draw results directory with
   a message that says so, and CI runs two jobs: a fast one for tests and a
   full one for the claims.
2. **Some tests could not pass in the fast job either**, for the same reason.
   They now skip themselves under reduced draws, and the full-pipeline job runs
   the tests too, so nothing is skipped everywhere.
3. **Two files held their own copy of the same calibration target.** A repo
   whose entire argument is that its numbers cannot drift had a constant that
   could. There is now one definition, and a test that fails if a second
   appears.

None of these would have shown up in ordinary use, which is the point of
running the path the documentation tells other people to run.

---

## What outside evidence changed, September 2026

A research pass looked for real 2024-2026 outcomes that could confirm or break
the findings. It changed four things and confirmed three.

**The signed share was revised a second time.** The last correction measured it
as 8.0% by counting a missing agreement date as an unsigned project in every
region that records any dates. But West records about a third of the agreements
its operational projects signed, and Southeast under 4%, so their missing
dates meant nothing. Measuring each region's recording rate on operational
projects, which all signed, and keeping only regions that record at least half,
the share is 12.1% and coverage 46.9%. A larger uncertainty remains: this data
release shows 12.0% of agreement-signers' capacity withdrawing where Berkeley
Lab's 2026 edition shows 41%. If that gap is withdrawn signers losing their
dates, the implied share is 61.1% and coverage 63.7%. Track 10 now reports the
whole range, and the F13 retraction holds across all of it.

**The exemption had been overstated roughly fourfold.** It was modeled as a
random share of withdrawals. Modeled as the actual rules, in which a project is
excused only if its own cost rose past a threshold before it left, PJM's
Decision Point III rule excuses 6.4% of withdrawals and Order 2023's thresholds
excuse 2.6%, moving coverage by under two points.

**"Coverage" was ambiguous by a factor of four.** It measured penalties
collected. CAISO's 2025 distribution sent 23.4% of forfeited funds to
still-needed upgrades and the rest to its transmission revenue requirement;
routed that way, 11.0% of the shift reaches the customers who bore it. Both are
now reported, and a required caveat stops either being quoted alone.

**A corroboration claim was withdrawn.** RELATED-WORK.md and F1 had presented
Heidari's (2026) cascade amplification as independent support for the cost
multiplier here. The two measure different things, withdrawals set off against
cost borne by survivors, so the comparison proved nothing.

**What the outside evidence confirmed.** SPP's DISIS-2024-001 stranded 63.9% of
allocated cost with the projects that withdrew, against 65.1% here. PJM's
Transition Cycle 1 reported post-decision cost increases of 1.58x and 1.75x,
inside the model's 1.17x to 1.91x band. The same cycle's underfunded upgrades
exceeded every forfeited deposit, consistent with coverage below full recovery.

**What it failed.** Three mechanism checks fail and are published as failures in
`results/external_validation.json`: real withdrawals are far burstier than the
model's independent timing (monthly dispersion 75.9 in PJM against 12.1), the
pooled agreement milestone understates current timelines, and this data release
under-records withdrawals by agreement-signers. None of the three moves a
headline by more than the ranges already reported; all three bound what the
model can claim.

## What an audit of the inputs changed, October 2026

Preparing the release for others to build on turned up three defects in how the
repository handled its own input, one comparison that counted different events
on its two sides, and an answer to a question registered in the roadmap.

**The input was not pinned.** `tools/fetch_data.py` downloaded whatever the
mirror's main branch held, so a commit to someone else's repository could have
changed every documented figure without any change to this one, and nothing
would have said why. The file is now pinned in `data/queue_source.json` by
mirror commit, size and SHA-256. The fetch refuses anything else, and falls back
to fetching the pinned commit with git when the tarball host is unreachable;
every run records the digest of the file it read; the claims guard refuses
results computed from a different file. The mirror's main branch has not moved
since 18 May 2026, so the earlier runs used the pinned file, and the full
pipeline rerun on it reproduces every documented figure.

**The frame cache ignored its input.** The cached analysis frame was keyed on
the cost parameters alone. Pointing `QUEUETAX_DATA` at another workbook, which
the NOTICE invited readers to do, would have returned the frame built from the
old one, and so would any edit to the ingest code. The key now covers the
workbook's digest and the source of the modules that build the frame.

**An interrupted download could have been committed.** The fetch writes through
a `.part` file that the ignore rules did not match. They match it now, and the
test that guards the ignore rules probes it.

**A comparison counted different events on its two sides.** The clustering
check simulated every withdrawn request but compared the result with the dated
withdrawals only. Dispersion grows with the event count, so in West, where 7.5%
of withdrawals carry a date, the model side counted about thirteen times the
events of the series it was compared with. Both sides now use the dated
withdrawals. The ISO figures barely move, dispersion is still 75.9 in PJM
against 12.1, and the check still fails, as it should.

**Roadmap item 3.8, answered no.** The question, registered before any run:
drawing withdrawals with the observed burst structure, does the 95th-percentile
stranded share rise by more than ten points? A burst share fitted to each
region's dispersion raises no region's by more than 1.5 points and moves the
system's 0.2 points down. Bursts widen the distribution instead, mostly
downward; see F15. Three things changed after the first run and are recorded
because each could have been chosen to flatter the answer. The draws were
doubled to 400 for steadier tails. The study-group comparison moved from the
95th percentile, which sits near 99% under either timing model and so cannot
discriminate, to how often a group's bill is mostly or entirely stranded. And
before the cascade was first run, West was dropped from fitting once it proved
unmatchable at any burst share with 7.5% of its withdrawals dated. The answer
to the registered question was the same before and after all three.

**Roadmap item 3.3, partly answered.** It asks whether the share of late
withdrawers that had signed exceeds 30%. No recording bar this release allows
puts it above a quarter: 10.3% admitting West, 12.1% at the default, 17.5% at
Berkeley Lab's 84% bar and 21.1% with ERCOT alone. The question stays open for
Berkeley Lab's 2026 edition, which records far more agreement dates.

## The headline policy finding, rescoped, and one finding retracted

This is the largest correction in the repository's history, and it came from
checking a published figure against the real queue rather than from a planned
attack.

A news article cited Berkeley Lab's 2025 data: 41% of projects that signed
interconnection agreements from 2000 to 2022 eventually withdrew. Asking the
queue the related question exposed an assumption track 10 had made silently.
The 20% penalty tier is for terminating an EXECUTED agreement, and track 10
assigned that tier to every project withdrawing after the median agreement
milestone, on tenure alone. In the regions that report agreement dates, only
8.0% of those projects had actually signed.

Correcting it moved three findings:

| finding | before | after | status |
|---|---|---|---|
| F12, penalty coverage of the cost shift | 77.5% | 45.5% | rescoped |
| F13, readiness screening and penalties conflict | conflict, fix at 10% | they cooperate | retracted |
| F14, harm-keyed flat rate | near 10% | near 21% | rescoped; flatness survives |

A second, independent error surfaced in the same pass. F14 averaged harm over
every simulated draw, including the roughly two thirds in which a withdrawal
shifted no cost and the rule's materiality test collects nothing. The flat
rate it reported did not recover the shift when actually applied: it recovered
45%. Restricted to the draws the rule collects on, the rate is about 21% and
recovers the shift to within half a percent, a self-check the model now passes
and did not before.

The two errors had one especially misleading effect. The last version of this
repository reported that two independent routes, attributing damage in F14 and
solving for timing neutrality in F13, landed on the same 10% figure, and
presented the agreement as corroboration. It was two errors agreeing. Both
routes are now computed correctly and do not agree, because there is nothing
for the second one to solve: the instruments were never in conflict.

What survived is worth stating as clearly as what did not. The penalty is too
small, not mis-shaped in a way that fights the reform. The harm it prices is
flat across phases, which survived the phase correction, the materiality
correction and a 43% change in the cost level. F13 stays in FINDINGS.md,
numbered and marked retracted, because a retraction that disappears is
indistinguishable from a finding that never existed.

## A calibration anchor that the primary source contradicts

Checking the calibration anchors against Berkeley Lab's technical brief, rather
than the news summary they were first read from, found that the two disagree.
Both give withdrawn PJM projects a mean of $599/kW. The brief gives a median of
$244/kW; the news summary gives $156/kW. One lab, one dataset, two medians.

The cost model is calibrated to a pooled target built from those figures, so
the choice moves the target: $103.7/kW derived from the news figure and
$145.2/kW under the technical brief. The same check found that the shipped
target, $110/kW, had been eyeballed rather than derived, and sits about 6% above
its own stated basis.

`tools/anchor_sensitivity.py` refits the model to the primary source's target,
tail and level both, and re-runs every headline. The refit moves the cost level
by 43% and moves no headline beyond the bound recorded in
`results/anchor_sensitivity.json`, and nothing changes direction or reading. The flatness of harm across phases, the finding most dependent on the
cost model, does not move at all.

The shipped calibration is kept, with the discrepancy recorded in `costgen.py`
and `calibration.py`, because switching would churn every documented figure for
changes of that size. The more useful result is the general one this confirms
directly for the first time: QueueTax's conclusions are claims about ratios,
and a 43% error in the cost level barely touches them.

## A limitation that was described wrongly

For its whole history this repository said Berkeley Lab's project-level cost
data "returns 403" and that "no mirror exists". Neither was established. The
first implied Berkeley Lab refused access; the second claimed a negative that
was never searched for properly, since a subject search had been run and a file
name search had not.

Searching by file name rather than by subject found the four workbook names on
their publication pages within minutes: `pjm_costs_2022_clean_data.xlsx`,
`miso_costs_2021_clean_data.xlsx`, `spp_costs_2023_clean_data.xlsx` and
`nyiso_2022_final_data_cleaned_publication_vfinal.xlsx`. Requesting one
produced the build proxy's own message, "Host not in allowlist", which is a
statement about this sandbox and not about the data.

So the central limitation of the repository is real but much smaller than it
was described: on an ordinary network it is three commands from being lifted.
The README, NOTICE, CITATION, ROADMAP and module docstrings now say that
precisely, and `tools/fetch_cost_data.py` and `tools/fit_observed_costs.py`
make it executable.

The same pass found that fetching the files and then running `git add -A`
would have committed Berkeley Lab's data, because `data/*.xlsx` only matches
one directory level. The NOTICE says the data is not redistributed; the ignore
rules now enforce it, and a test fails if they stop doing so.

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
