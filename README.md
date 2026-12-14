# QueueTax

[![DOI](https://zenodo.org/badge/1422638253.svg)](https://zenodo.org/badge/latest-doi/1422638253)

**Rule tested:** FERC Order 2023's withdrawal penalty makes a project that leaves the queue pay for the cost it shifts. **Verdict: Narrower than claimed.**

## The question

When a power plant gives up on connecting to the grid, it usually leaves behind
a bill. The transmission upgrades it triggered were scoped, sized and priced
with that project in the study group, and the projects still waiting inherit
what it walked away from.

FERC's Order No. 2023 knows this. It requires a withdrawing project to pay a
penalty of 5%, 10% or 20% of its assigned network upgrade cost, escalating by
how far it got, and it requires that money to be spent inside the same cluster
offsetting the cost increase borne by the customers who stayed.

Nobody appears to have checked whether those numbers add up. That is this
repository's question:

> **How much cost does a withdrawal actually shift onto the projects behind it,
> and does the penalty FERC set cover it?**

## The answer

**The shift is large and it compounds with queue depth.** Surviving projects pay
1.91x their original assignment when the upgrade is already committed, 1.17x
when it is re-scoped to whoever is left, and 65.1% of the scoped cost is
stranded if nobody downstream is billed at all. In study groups of two the
multiple is 1.36x; it reaches 3.02x in groups of twenty or more.

**The penalty covers about half of that shift, and less reaches the people
who bore it.** Collected penalties come to 46.9% of the cost shifted onto the
customers who stayed. Every bound around that figure is reported: had every
withdrawal paid the 5% restudy tier, 23.7%; had every one paid the 20% tier for
abandoning a signed agreement, 94.6%.

Collected is not delivered. Order No. 2023 routes penalty funds to the
remaining customers' studies and shared upgrades, but CAISO's 2025 distribution
sent only 23.4% of its forfeited funds to still-needed network upgrades and the
rest to its transmission revenue requirement. Routed that way, 11.0% of the
shift reaches the customers who carried it. Which of the two numbers matters
depends on the provider, and this repository now reports both.

**What sets the collected figure is who actually signed.** The rule charges 20%
only for terminating an executed agreement, and queue tenure is not evidence of
one. In the three regions that record at least half of signed agreements,
correcting for how often an agreement goes unrecorded, 12.1% of projects
withdrawing after the median agreement milestone had in fact signed. That
estimate has been revised twice, and all three versions are published: an
earlier version assumed every late withdrawer had signed, which put coverage at
76.8% and drove a finding that did not survive; a second counted missing dates
in poorly recorded regions as unsigned projects, which put it at 8.0%. The
remaining uncertainty is real. This data release shows far fewer
agreement-signers withdrawing than Berkeley Lab's 2026 edition does, and if
that gap is withdrawn signers losing their agreement dates, coverage could be as
high as 63.7%. It cannot reach full recovery under any reading the data
supports.

**Two provisions bound it further.** If an upgrade is already under
construction and cannot be re-scoped, the shift is five times larger and
coverage falls to 9.9%. The penalty exemption for customers whose own costs
spiked matters much less than it looks: applied as the actual rules rather than
as an assumed share, PJM's penalty-free exit at Decision Point III excuses
6.4% of withdrawals and takes coverage to 45.0%, and Order 2023's own thresholds
excuse fewer. An earlier version of this repository modeled the exemption as a
random quarter of withdrawals, which drops coverage to 34.9% and overstated the
exemption's reach roughly fourfold.

**The harm does not escalate, and the schedule does.** Ask what each
withdrawal actually costs the customers who stayed, as a share of its own
assigned network upgrade cost, and the answer barely moves across phases:
20.9%, 21.2% and 20.9%. The harm escalates by 1.013x across phases; the
schedule escalates fourfold. A flat rate near 21% of assigned network upgrade
cost would recover the shift in full. The published tiers of 5%, 10% and 20%
sit below that everywhere except at the top.

**And the reform's two instruments cooperate.** Order No. 2023 also tightened
readiness requirements, whose purpose is to push non-viable projects out
earlier. Pulling withdrawal timing forward by 40% cuts the cost shift by 27.6%,
and although it moves some withdrawals into cheaper tiers, the cost left
uncovered still falls by 18.6%. That holds at every signed share the data can
support; the two instruments only conflict if essentially every late
withdrawer had signed, which the data rules out.

So: the penalty recovers about half the harm it exists to offset, often less
of it reaches the customers who bore it, and the schedule that would recover all
of it is flat rather than escalating, at roughly four times the rate the rule
charges for a withdrawal during restudy.

**Checked against what actually happened.** Three published 2024-2026 outcomes
land on the model: SPP's DISIS-2024-001, where 63.9% of allocated cost belonged
to the projects that withdrew against 65.1% stranded here; PJM's Transition
Cycle 1, whose reported post-decision cost increases of 1.58x and 1.75x fall
inside the model's band; and the same cycle's underfunded upgrades, which
exceeded every forfeited deposit. Three checks fail and are reported as
failures, in `results/external_validation.json`: withdrawal timing is more
bursty than the model allows, current agreement timelines are later than the
pooled median it uses, and this data release under-records withdrawals by
agreement-signers. The first of those became an experiment. With bursts fitted
to the observed ones, the cascade's range widens but its upper tail does not
rise, and the headline moves 1.3% (finding F15).

## Building on this

The modeled dollars are the repository's central limitation, so there is a
tested interface for replacing them. If you can reach Berkeley Lab's
project-level cost data, or have any comparable table:

```bash
python -c "from queuetax.shared import observed_costs as oc; \
           from queuetax.shared.data import queue_frame; \
           p, r = oc.fit_cost_curve(queue_frame(), oc.load_observed_costs('costs.csv')); \
           print(r); oc.write_params(p, 'params.json')"
QUEUETAX_COST_PARAMS=params.json python -m queuetax.run_all
```

That refits the engineering cost curve to measured dollars in your own
population and re-runs every track against it. [EXTENDING.md](EXTENDING.md)
covers what the fit can and cannot identify, how to add a track, which parts of
the model are reusable on their own, and which guards will fight a change and
why.

## How much to trust this

Every dollar here is modeled. The costs in this repo are modeled from a
documented engineering cost curve calibrated to Berkeley Lab's published
summary statistics.

The reason is narrower than it sounds, and worth stating precisely. Berkeley
Lab's project-level interconnection cost workbooks for PJM, MISO, SPP and NYISO
are public and free. They are missing here only because the environment this
repository was built in restricts outbound traffic to an allowlist that does
not include the host serving them. From an ordinary machine this limitation is
three commands from being fixed:

```bash
python tools/fetch_cost_data.py
python tools/fit_observed_costs.py data/costs/*.xlsx
QUEUETAX_COST_PARAMS=data/costs/params.json python -m queuetax.run_all
```

That refits the cost curve to measured dollars and re-runs every track against
it. See [EXTENDING.md](EXTENDING.md) for what the fit can and cannot identify.

Everything else is real: 32,493 interconnection requests from 2000 to 2024,
5,572 GW of capacity, nine regions and 3,662 study areas, with capacities,
technologies, counties, request dates and statuses from Berkeley Lab's "Queued
Up" 2025 release. 27.9% of requests carry a published cluster label, and
withdrawal dates are reported where the entity publishes them.

**So QueueTax measures how an allocation rule redistributes cost across a real
queue population.** It does not measure the level of interconnection costs, and
no result here should be read as doing so. Ratios are the output; price tags
are not. [POLICY.md](POLICY.md) maps every modeled construct to the provision
it represents and names each simplification.

![Withdrawal penalty coverage](figures/fig8_track10_penalty.png)

## Two constraints that keep the model honest

The modeled dollars are built so they cannot smuggle in the answers the tracks
are supposed to test:

- **no technology term** in the cost model, so track 4's technology gradient
  comes from real siting rather than an assumption
- no outcome term, so cost cannot predict withdrawal by construction, which is
  why track 5 answers a different question than the one originally posed

Both are enforced by tests that permute those columns and assert that not a
dollar moves. The substitution itself is stated at the top of
[`queuetax/shared/costgen.py`](queuetax/shared/costgen.py) rather than buried.

## Method

| # | Question | Data | Method | Status |
|---|----------|------|--------|--------|
| 1 | Does cluster study change what a project is assigned, versus serial study? | real queue, real cluster labels where published | within-project paired comparison, Wilcoxon signed-rank | redistribution direction robust; the size of the system-wide saving is not |
| 2 | How much of a withdrawn project's cost lands on the projects behind it? | real withdrawal rates, timing and agreement dates | Monte Carlo over withdrawal sequences, three tariff treatments | headline, quoted as a range over the scoping window |
| 3 | Does first-ready-first-served beat first-come-first-served? | real cohorts, readiness fitted out of sample, observed completion times | queue-service simulation calibrated to real durations, with a permutation null | synthetic policy counterfactual |
| 4 | Do allocation rules favour some technologies? | real technology tags and siting | per-project rule swing, interaction test, locus-clustered errors | null within clusters, significant across regimes |
| 5 | Does assigned cost cause withdrawal? | real tenure, real statuses | Cox proportional hazards, negative control, calibration inversion | question rescoped, see below |
| 6 | Does the cascade generalize beyond PJM? | all nine regions | track 2 re-run per region | it does, and PJM is not the worst case |
| 7 | Does the headline survive an independently written engine? | same inputs | second implementation, no shared allocation code | agrees to within 0.34% |
| 8 | Can the headlines be broken on purpose? | ten attacks | falsification harness | 10 of ten attacks left the claims standing, one rescoped |
| 9 | Is the balancing authority the right unit, or does exposure vary more between utilities inside one? | real transmission owner labels | per-utility exposure against a within-region permutation null | mostly a null: three quarters of the apparent utility spread is slicing noise |
| 10 | Does the Order 2023 withdrawal penalty cover the cost shift it exists to offset, and what would a schedule keyed to the harm look like? | the rule's own tiers, materiality test and exemption, and which withdrawing projects actually signed | penalties collected against cost shifted; then each withdrawal's marginal contribution to what the others pay | 46.9% as written; the harm-keyed schedule is flat near 21% where the rule escalates 4x |

## Findings

**The cascade is real and it scales with queue depth.** Under a committed
upgrade, surviving projects pay 1.91x what they were originally assigned. In
study groups of two the multiple is 1.36x; it reaches 3.02x in groups of twenty
or more. If the tariff instead re-scopes the upgrade to the survivors, the
multiple falls to 1.17x, which makes restudy rights worth more than they
usually get credit for.

**How firm is that 1.91x.** Not very, and the imprecision is in one specific
place. Monte Carlo noise is negligible: the seed-to-seed spread of 0.46% is two
orders of magnitude smaller than the effects being measured. What moves the
number is when an upgrade cost becomes firm, which the repo now anchors to real
data rather than assuming: the observed median from request to interconnection
agreement is 792 days, and the cost estimate that drives withdrawal decisions
arrives before that. Across the whole defensible window the cascade runs 2.14x
at one year to 1.48x at three, so read the finding as "roughly 1.5x to 2.1x,
1.91x at the working assumption", not as a point estimate.

**Cluster study moves cost off most projects and onto a few.** 72.5% of
projects are assigned less under cluster study than under serial study, 17.0%
are assigned more, and the shift is a change of shape rather than of level: the
25th percentile assignment rises while the 99th percentile falls by a third.
Clustering also cuts total upgrade spend, but by how much is the weakest number
in the repo and it is stated as a range: 28.8% at the conventional 0.70 scaling
exponent and 15.3% at the exponent implied by Berkeley Lab's published
project-size gradient, with the cost level refitted at each so the two differ
only in gradient. The published gradient points at the low end, so read the
saving as roughly one sixth of upgrade spend rather than three tenths.

That exponent is the only modeling choice in the repo that changes a headline
rather than a decimal, and `results/exponent_robustness.json` reports every
exponent-sensitive result at both values. The saving moves by 87.5%; nothing else
does. The cascade moves by 4.1% across the two exponents, the regional spread by
3.1%, and the redistribution direction not at all. At the
evidence-implied exponent the model also passes three of the four held-out cost
checks rather than two.

**The headline covers most of the money, but that depends on how wide a shared
constraint really is.** Study groups of one have no cascade by construction, so
the finding speaks for the multi-member groups: 51.0% of the groups that trigger
an upgrade, carrying 71.1% of the system's upgrade dollars. Narrow the shared
constraint from provider-plus-county down to individual points of
interconnection and the cascade only drops to 1.67x, but its reach falls to
33.8% of upgrade dollars at point-of-interconnection scale. The size of the
effect is robust; how much of the system it touches is not.

**Cutting finer than the region mostly produces noise, not insight.** Exposure
by transmission owner looks like it varies more than exposure by region: 1.93x
between the highest and lowest of 65 utilities, against 1.42x across the nine
regions. That comparison is a trap. Shuffling utility labels within each region,
which keeps every region and every utility's group count and destroys only which
groups belong to whom, produces a spread of 1.71x on its own. Only 24.3% of the
variance is real structure. Something is there (p = 0.02, and the region explains
23.3% of utility-level variance against 42.0% under random labels), but the raw
spread overstates it roughly fourfold, and the balancing authority survives as a
defensible unit of analysis.

**The cascade generalizes across regions, and PJM is middling.** Dollar-weighted
inflation ranges from 1.58x in ERCOT to 2.24x across the nine regions, with PJM
sixth of nine. Regional variation is mostly one variable wearing a regional
label: it correlates with the regional withdrawal rate at r = 0.74 (p = 0.02).

**Withdrawals come in bursts, and bursts widen the cascade's range rather than
raise its top.** Real monthly withdrawal counts are far more dispersed than
independent timing produces, 75.9 in PJM against 12.1. Fitting the share of
withdrawals that leave on their study cohort's shared date reproduces each
region's burstiness with about half synchronized in PJM, MISO and CAISO, and
none in ERCOT, the one region that studies requests individually rather than in
clusters with shared decision points. Rerun with those shares, no region's
95th-percentile stranded share rises by more than 1.5 points, against the ten
points the question was registered with. The bands widen instead, mostly
downward, with MISO's 1.74 times as wide: a cohort that leaves together before
its upgrade is scoped strands nothing, while small groups were already at the
ceiling when they leave together after it.

![Withdrawal bursts: real dispersion, and the cascade's range with and without them](figures/fig9_track2_bursts.png)

**A technology-neutral rule is not a technology-neutral outcome.** Switching
between cost causation and postage stamping inside a cluster moves almost
nothing, for an arithmetic reason: at a saturated locus the two rules are the
same calculation. Switching regimes, from serial participant funding to cluster
postage stamping, moves a spread of $257/kW across technologies (p < 0.001),
worth about $138/kW to solar and roughly nothing to gas.

**A request-time readiness screen knows less than the reform assumes.** Public
information at request time predicts eventual withdrawal with an AUC of 0.62 on
a later cohort. Ordering the queue on that much signal removes 6.2 percentage
points of early study capacity from projects that never interconnect, while the
null signal moves it 0.5 points. The pipeline's study duration is solved against
the observed median of 1,310 days from request to commercial operation for the
same cohort, and the primary metric is provably unaffected by that calibration.

**Cost cannot be shown to cause withdrawal here, and the size of the required
coupling is the interesting part.** Modeled cost carries a hazard ratio of 0.99
per doubling against real withdrawal, exactly as it should, since the model
cannot see outcomes. Reproducing Berkeley Lab's observed eight-fold cost gap
between withdrawn and completed projects would need an odds ratio of 1.69 per
doubling of assigned cost; queue congestion and exposure alone produce only
2.5% of that gap.

## Why you can trust the numbers

- **Provenance is separated.** Real records and modeled dollars are labelled at
  the schema level ([`schema.py`](queuetax/shared/schema.py)) and in every
  results file.
- **The input is pinned, end to end.** `data/queue_source.json` names the one
  workbook every figure here was computed from: the mirror commit, the size and
  the SHA-256. `tools/fetch_data.py` refuses any other file, every run records
  the digest of the file it actually read, and the claims guard refuses results
  computed from a different one. Before October 2026 the fetch took whatever
  the mirror's main branch held; the full pipeline was rerun on the pinned file
  and every documented figure reproduced.
- **Two ingest traps are pinned by tests.** LBNL dates are Excel serials needing
  the 1899-12-30 origin, and outcomes must come from status: only 50.8% of
  withdrawn projects report a withdrawal date, so a date-based rule would
  understate withdrawal roughly two-fold.
- **The arbitrary choice was checked against reality.** The 12-month cluster
  window is a modeling choice, so track 1 re-runs on entities that publish real
  cluster labels; the two disagree by one percentage point.
- **The two parameters that drive the results are measured, not asserted.** The
  scoping milestone is anchored to observed interconnection agreement dates and
  reported across the whole window; the study duration is solved against
  observed completion times. Both anchors carry their coverage limits in
  `shared/milestones.py`.
- **Missing data is labelled, not averaged.** NYISO and SPP report no withdrawal
  dates at all; West and Southeast report few. Those four regions borrow a
  pooled timing distribution and are flagged in every table and figure.
- **The headline is reproduced independently.** Track 7 rebuilds the queue
  sequencing, allocation and cascade arithmetic in a different style with no
  shared allocation code. The two engines agree to within 0.34%.
- **The conclusions survive a 43% error in the cost level.** Berkeley Lab's
  technical brief and its news summary publish different medians for withdrawn
  PJM projects, and choosing one over the other moves the cost level by 43% and
  no headline by more than 5.1%. The findings are claims about ratios, and
  `results/anchor_sensitivity.json` shows directly that they behave like it:
  $145.2/kW under the technical brief against the shipped $110/kW target, with
  every conclusion intact.
- **The cost model is scored against facts it was never fitted to.** Only two
  numbers were used to calibrate it. Four other published aggregates are checked
  in `results/validation.json`: it reproduces the point-of-interconnection cost
  level and the PJM-over-SPP ordering, and it fails on the network share of
  total cost (89.5% against a published 70-85%) and on the project-size gradient
  (too steep, which is what forced the saving claim above into a range). The
  failures are published, not fixed by re-fitting.
- **The claims are guarded.** `tools/check_claims.py` pairs every figure in this
  file with the results that produce it, fails on drift, requires the caveats to
  stay, and rejects overclaiming phrasings. 245 tests cover the rest.
- **It is checked against what actually happened, and the failures are
  published.** `results/external_validation.json` scores the mechanisms against
  2024-2026 cluster outcomes: three pass and three fail, and the failures bound
  what the model can claim. Every outside figure comes from one sourced ledger,
  `data/external/evidence.csv`, with its URL, date, and whether the source is
  primary or an analyst's reading of primary data.
- **It is positioned against the literature, after the fact.**
  [RELATED-WORK.md](RELATED-WORK.md) says which findings are new, which
  corroborate someone else by a different method, and which are superseded by
  work that had better data. The first pass produced a new falsification attack
  and changed how track 5 is framed. The second, into the compliance and
  stakeholder record, found an error in how this repo described the penalty
  exemption and corrected it.
- **The regulation is represented, not paraphrased.** [POLICY.md](POLICY.md)
  maps every modeled construct to the provision it stands for, names each
  simplification, and lists what is not represented at all.
- **It has been verified from nothing.** A clean virtual environment, a PyPI
  install, the documented data fetch, the pipeline, the tests and the guard,
  run end to end. The deterministic tracks come out bit-identical to the
  committed results under different numpy, scipy and scikit-learn versions,
  including the Cox model and the signed-rank test.
- **Attacks are on the record.** [FALSIFICATION.md](FALSIFICATION.md) documents
  ten deliberate attempts to break these claims, what survived, what got
  rescoped, and the three statistical traps caught during the build.

## What this cannot tell you

- **Nothing about the level of interconnection costs.** The dollars are modeled.
  Rules and ratios are the output; price tags are not.
- **Nothing about why interconnection got expensive.** The congestion mechanism
  predicts a 14% decline in cost per kW from the 2000s to the 2020s, while
  Berkeley Lab observes roughly a doubling. That held-out check failed, and it
  is reported rather than fitted away, so this repo cannot be used to explain
  cost escalation over time.
- **Nothing measured about first-ready-first-served.** Track 3 is a simulation
  of a stated queue-service model, run before the real outcome data exists.
- **Nothing causal about cost and withdrawal.** See track 5.

## Layout

```
queuetax/shared/     schema, LBNL ingest, cost synthesis, allocation engine,
                     withdrawal hazard, withdrawal bursts, observed
                     milestones, held-out and external validation, the
                     observed-cost substitution seam
queuetax/tracks/     ten independent tracks, one question each
tools/               fetch_data.py, fetch_cost_data.py, fit_observed_costs.py,
                     calibrate_costs.py, exponent_robustness.py,
                     anchor_sensitivity.py, collect_meta.py, check_claims.py
results/             one JSON per track plus validation.json, meta.json and
                     run_mode.json, which is what check_claims verifies against
figures/             9 figures
data/                queue_source.json (the input pin) and external/evidence.csv
tests/               245 tests
```

## Reproduce

```bash
pip install -e ".[dev]"
python tools/fetch_data.py         # LBNL workbook, ~14 MB, pinned and SHA-256 checked
python -m queuetax.run_all         # ~25 min from a cold cache; --quick for fewer draws
pytest -q
python tools/check_claims.py
```

Every finding above has a one-line reproduce command in
[FINDINGS.md](FINDINGS.md).

## Independence

QueueTax is an independent personal research project. This is independent
personal work, done on my own time. It is not connected to my employer and uses
no employer data, information or resources. It uses public data only:
Berkeley Lab's published "Queued Up" release, FERC orders and published
summary statistics. No non-public, internal, confidential or
commercially sensitive information appears anywhere in this repository or its
history.

Track 9 reports exposure by transmission owner. Its worked example is picked by
rule, not by result: the PJM owner with the most study groups (AEP). Those
figures are derived entirely from the public LBNL queue, and given that track's
own finding, that utility's number is statistically indistinguishable from the
median of its peers.

## Data and license

Code is Apache-2.0. The LBNL workbook is not redistributed here;
`tools/fetch_data.py` downloads it from a public mirror pinned to one commit
and checks its SHA-256, and [NOTICE](NOTICE) records the provenance, what is
not Berkeley Lab's, and the terms the data keeps. If you have Berkeley Lab's
own copy, `python tools/fetch_data.py --from-file <path>` says whether it is
byte-identical to the file the results came from. If you use QueueTax, cite
Berkeley Lab for the queue data.
