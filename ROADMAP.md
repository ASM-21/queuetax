# Roadmap

Ordered by how much each item would change what the repo can claim, not by
effort.

## 1. Replace the modeled dollars with observed ones

The single change that would upgrade every track. Berkeley Lab publishes
project-level interconnection cost data for PJM, MISO, SPP, ISO-NE, NYISO and
three non-ISO balancing authorities, roughly 2,100 studies. It was unreachable
from this build environment (emp.lbl.gov returns 403) and no mirror was found.
With it:

- track 1 compares assigned costs that were actually assigned
- track 2's cascade runs on real scoped upgrade costs
- track 5 becomes the causal question it was originally posed as, instead of a
  calibration inversion
- the failed held-out check (below) becomes testable rather than an open flaw

Anyone who can reach emp.lbl.gov can do this: point `QUEUETAX_DATA` at the
queue file, add a cost loader alongside `costgen`, and the allocation engine
takes real dollars without modification.

## 2. Explain the cost escalation the model cannot

The congestion mechanism predicts a 14% DECLINE in cost per kW from the 2000s
to the 2020s. Berkeley Lab observes roughly a doubling. Something real is
missing: upgrades reaching further from the point of interconnection, equipment
cost inflation, or a change in what studies scope. Until that gap closes, no
track here should be read as explaining why interconnection got expensive.

## 3. A better electrical locus

Study areas are transmission provider plus county, which is a proxy for
"shares a constraint". Point-of-interconnection names exist for 92% of requests
but average only 1.4 projects each, too thin to study. A real fix would map
requests to substations or to the constrained elements named in study reports.

## 4. Withdrawal timing where it is not reported

NYISO and SPP report no withdrawal dates at all, and West and Southeast report
few. Those four regions borrow a pooled timing distribution today. State
commission filings and ISO queue snapshots could recover real timing.

## 5. Track 3 against actual outcomes

First-ready-first-served took effect under Order 2023. When post-reform cohorts
mature, the counterfactual in track 3 can be replaced with a comparison against
what happened, and the simulated version becomes the pre-registration.

## 6. Load interconnection

The dataset covers generation. Large load interconnection (data centres in
particular) now triggers the same upgrades and the same allocation fights, and
the engine here would take it directly.
