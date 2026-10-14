# Roadmap

Ordered by how much each item would change what the repo can claim, not by
effort.

## 1. Replace the modeled dollars with observed ones

The single change that would upgrade every track, and it is now one command
rather than an open problem. Berkeley Lab publishes project-level
interconnection cost workbooks for PJM, MISO, SPP, ISO-NE, NYISO and, since
February 2026, several non-ISO balancing authorities. They are public and free.
They are absent here only because the build environment's network allowlist
excludes the host serving them; `tools/fetch_cost_data.py` carries the exact
URLs and `tools/fit_observed_costs.py` turns them into pipeline parameters.
With them:

- track 1 compares assigned costs that were actually assigned
- track 2's cascade runs on real scoped upgrade costs
- track 5 becomes the causal question it was originally posed as, instead of a
  calibration inversion
- the failed held-out check (below) becomes testable rather than an open flaw

Anyone on an unrestricted network can do this in three commands:
`tools/fetch_cost_data.py`, then `tools/fit_observed_costs.py`, then
`QUEUETAX_COST_PARAMS=... python -m queuetax.run_all`. The loader, the fitter
and the join-quality report already exist and are tested.

## 2. Fix the two published facts the cost model misses

The held-out scorecard (`results/validation.json`) fails two of four checks, and
both failures are actionable:

- **Economies of scale are too steep.** The model's project-size gradient is
  0.41 where Berkeley Lab's published gradient is about 0.67, implying a cost
  exponent near 0.90 rather than 0.70. Rather than silently switching, both
  exponents are now computed with the cost level refitted at each, and published
  in `results/exponent_robustness.json`: only the cluster-saving claim depends
  on the choice, and at 0.90 the model passes three of four held-out checks
  instead of two. Making 0.90 the default is still a live option; the reason it
  is not already is that the published gradient is a solar network-cost
  relationship bundling effects beyond pure scaling, so reading an exponent off
  it remains an interpretation, and the dual report costs a reader nothing.
- **Direct-assignment cost is too small a share.** Network upgrades are 89.5% of
  modeled total cost against a published 70-85%. This one cancels out of every
  allocation comparison, so it is cosmetic for current results, but it would
  matter to anyone reading cost levels off this repo, which they should not be
  doing anyway.

## 3. Research tracks that 2024-2026 outcomes now make possible

A research pass in September 2026 turned up real post-Order-2023 outcomes that
make several questions answerable for the first time. Ranked by policy
relevance and feasibility with public data, each with the falsifiable question
it would settle:

1. **SPP DISIS-2024-001 as a natural experiment.** After 122 projects and about
   $19.3B of allocated cost left following Phase 1, SPP will restudy. In the
   first post-withdrawal restudy, does the median surviving project's network
   upgrade allocation rise by more than 17%, the re-scoped benchmark here?
2. **A penalty-flow ledger.** `data/external/evidence.csv` seeds it with
   CAISO's 2024 and 2025 distributions. Across CAISO, PJM and MISO for
   2024-2026, does less than half of forfeited withdrawal money reach surviving
   cluster members' network upgrade obligations?
3. **The signed share, measured properly.** Berkeley Lab's 2026 edition records
   agreement dates for 92% of MISO, 98% of SPP and 95% of ERCOT requests. Rerun
   `signed_share_after_agreement_milestone` against it. Is the share of late
   withdrawals that had signed above 30%, and does coverage move more than ten
   points? Track 10's sweep says what each answer would imply. Partly answered
   in October 2026 for this release: no recording bar it allows puts the share
   above a quarter (10.3% to 21.1%, `signed_share_measurement.by_threshold`).
   The 2026 edition is still the real test.
4. **Proportional impact against per-MW allocation**, for the pending PJM
   compliance proceeding. When the largest distribution-factor contributor to
   a shared upgrade withdraws, is the survivor multiplier under proportional
   impact at least 1.2 times the per-MW multiplier?
5. **Harm-keyed refunds in production.** SPP's Attachment V refunds financial
   security when no lower-queued request faces higher costs from a withdrawal.
   Did retained security track the cost imposed on lower-queued projects with
   a correlation of at least 0.5?
6. **Fast-track crowd-out.** Do cluster projects sharing constraints with MISO
   ERAS or PJM Reliability Resource Initiative projects receive network
   upgrade allocations at least 20% higher per kW than comparable projects
   that do not?
7. **Large-load cascades**, following FERC's June 2026 show-cause orders.
   Where large loads are studied alongside generators, would withdrawal of a
   300 MW load strand at least 10% of the shared upgrade cost assigned to
   co-studied generators?
8. **Withdrawal bursts. Answered no, October 2026 (F15).** The external
   validation fails on clustering: real monthly dispersion reaches 75.9 in PJM
   against 12.1 from the model. Does drawing withdrawals with the observed burst
   structure raise the 95th percentile stranded share by more than ten points?
   Fitted to each region's dispersion, bursts raise no region's by more than
   1.5 points; they widen the range, mostly downward. The follow-up the answer
   points to: tie each cohort's burst to its study calendar. Order No. 2023
   puts decision points directly after study results, which would move bursts
   systematically after scoping and change how many projects leave late, not
   just when they leave together. That needs the study dates in item 6.

## 4. Explain the cost escalation the model cannot

The congestion mechanism predicts a 14% DECLINE in cost per kW from the 2000s
to the 2020s. Berkeley Lab observes roughly a doubling. Something real is
missing: upgrades reaching further from the point of interconnection, equipment
cost inflation, or a change in what studies scope. Until that gap closes, no
track here should be read as explaining why interconnection got expensive.

## 5. A better electrical locus

Study areas are transmission provider plus county, which is a proxy for
"shares a constraint". Point-of-interconnection names exist for 92% of requests
but average only 1.4 projects each, too thin to study. This matters more than it
looks: attack (i) shows the cascade's size survives a narrower locus, but the
share of system dollars it speaks for falls from 71.1% to 33.8%, so the locus
definition sets the reach of the entire repo. A real fix would map requests to
substations or to the constrained elements named in study reports.

## 6. A tighter anchor for when upgrade costs become firm

Track 2's scoping milestone is now bracketed by observed interconnection
agreement dates rather than asserted, but the bracket is wide: the cascade runs
1.48x to 2.14x across it, which is most of the headline's uncertainty. System
impact study completion dates, which is when the cost estimate actually lands,
would close it. Those exist in ISO queue postings and study reports, not in the
LBNL file. They now matter twice: F15's burst experiment draws a cohort's
shared withdrawal date independently of when its costs are scoped, while real
decision points follow study results by design.

## 7. Withdrawal timing where it is not reported

NYISO and SPP report no withdrawal dates at all, and West and Southeast report
few. Those four regions borrow a pooled timing distribution today. State
commission filings and ISO queue snapshots could recover real timing.

## 8. Track 3 against actual outcomes

First-ready-first-served took effect under Order 2023. When post-reform cohorts
mature, the counterfactual in track 3 can be replaced with a comparison against
what happened, and the simulated version becomes the pre-registration.

## 9. Push track 9 past the noise floor

Utility-level exposure clears its permutation null only narrowly, and the real
component is a quarter of the raw spread. Two things would sharpen it: a higher
minimum group threshold, which trades utilities for precision and would show
whether the effect grows or vanishes as noise is removed, and real cost data,
which would replace a simulated exposure estimate with a measured one. If the
real component grows under both, utility-level allocation policy becomes worth
arguing about; if it does not, the region is the right unit and the question is
settled.

## 10. Price the penalty against the deposits that actually back it

Track 10 assumes every assessed penalty is collected. Order No. 2023-A caps a
penalty at the amount collected from interconnection customers, and the
schedule sets a floor at the study deposit, so the real ceiling is a deposit
ledger the model does not have. FERC published the deposit tiers; pairing them
with the commercial readiness deposits that escalate to 20% of estimated
network upgrade costs would turn the coverage ratio from an upper bound into a
range. This is the single largest caveat on F12.

## 11. Cut the full-pipeline runtime

The claims job runs the full pipeline, the tests and the exponent table, which
is about twenty minutes. Most of it is track 1, which rebuilds two complete
study passes over 32,493 projects for every allocation rule, and track 8, which
rebuilds them again for each attack. Caching study results keyed by
(method, rule, params) would cut both several-fold and make the verified path
cheap enough to run on every push.

## 12. Load interconnection

The dataset covers generation. Large load interconnection (data centres in
particular) now triggers the same upgrades and the same allocation fights, and
the engine here would take it directly.
