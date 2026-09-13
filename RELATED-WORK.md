# What is already known, and what this adds

Written after the results, not before, which is the honest order to admit to.
The literature search that produced this document also produced a new
falsification attack and changed how track 5 is framed, both noted below.

---

## The closest work

**Zahra Heidari, "The U.S. Interconnection Queue System: Cascading
Vulnerability Analysis and a Resilience Engineering Framework,"
arXiv:2609.10455, September 2026.**

Same question, same underlying data, completely different method. Heidari
models the queue as a complex adaptive system and studies withdrawal cascades
with a stylized network contagion simulation, plus a statistical analysis of
withdrawal timing across seven ISO/RTOs. QueueTax simulates the cascade
directly on the real queue population with an engineering cost model and the
tariff's own treatments.

**Where the two agree.** Heidari reports net cascade amplification of 1.0 to
1.5x at low-to-moderate connectivity, average network degree of 3 to 10.
QueueTax reports 1.36x for study groups of two and 2.23x for groups of five to
nine, under the committed-upgrade treatment. Two methods with almost nothing in
common landing in the same range is worth more than either result alone.

**Where they diverge, and why that is reassuring.** Heidari finds a
phase-transition-like shift to systemic instability at degree 20, exceeding
8.7x amplification. QueueTax finds 3.02x in groups of twenty or more, with no
instability anywhere. The explanation is in Heidari's own caveat: the phase
transition is a boundary condition of the stylized network that disappears
under pro-rata redistribution. QueueTax's headline rule IS pro-rata. The two
results are not in conflict; the second is what the first predicts for the
allocation rule the second uses.

**Where Heidari is right and this repo was wrong.** The paper's empirical
contribution is that withdrawals are temporally clustered, with dispersion
indices of 5.0 to 102.4, and concentrated within technology categories in every
region tested. QueueTax drew withdrawals independently. That was not a
considered choice, it was an unexamined default, and it is contradicted by
evidence on the same dataset.

Attack (j) in [FALSIFICATION.md](FALSIFICATION.md) was added in response.
Imposing within-group correlation through a Gaussian copula, which leaves every
measured marginal withdrawal rate exactly unchanged, moves the cascade from
1.91x to 1.66x at a correlation of 0.4. Clustering makes the survivor cascade
SMALLER, because it produces more groups where everyone leaves, and a group
with no survivors strands its cost rather than shifting it. The headline
survives, at a lower value, and the independence assumption is now a swept
parameter rather than a silent one.

## On cost as a cause of withdrawal

**"An Empirical Analysis of the Interconnection Queue," NBER Working Paper
31946 (2023), Johnston and coauthors.**

This paper does what track 5 could not. Using project-level data, it finds that
high interconnection costs are a key factor in a generator's decision to
withdraw, estimates a dynamic structural model of the queue, and evaluates
policy reforms including entry fees and changes to how costs are assessed.

Track 5 asks the same question and answers a different one, because QueueTax
generates costs from a model that cannot see outcomes, so testing whether those
costs predict withdrawal would test the simulator. What track 5 reports instead
is an inversion: what coupling strength would be needed to reproduce Berkeley
Lab's published cost gap between withdrawn and completed projects, which comes
out at an odds ratio of 1.69 per doubling of assigned cost. That is a
second-best answer to a question this paper answers first-best. A reader who
wants the causal estimate should go there, and track 5's docstring says so.

The same paper quantifies a congestion externality, slower study returns when
more generators are ahead in the queue, which QueueTax does not model at all.
Track 3's pipeline has a restudy penalty but no queue-position congestion term.

## The data, and the cost anchors

**Berkeley Lab, "Queued Up" (2025 release)** supplies every real quantity in
this repository: the requests, capacities, technologies, locations, dates,
statuses, cluster labels and withdrawal dates.

**Berkeley Lab's interconnection cost work**, including the PJM territory
analysis and the SPP briefing, supplies the published summary statistics the
cost model is calibrated to and validated against. Two figures are worth
recording side by side, because they bracket the gap track 5 inverts: in PJM
for 2020-2022, withdrawn projects carried roughly 7.9 times the network upgrade
cost of complete ones; in SPP, average costs for withdrawn projects are about
five times those of complete projects. Track 5 uses the PJM figure. Using the
SPP figure instead would lower the implied coupling.

That project-level cost data is the top item on [ROADMAP.md](ROADMAP.md) for a
reason: it would convert this repository's central limitation, modeled dollars,
into a measurement.

## The policy

**FERC Order No. 2023 and Order No. 2023-A** are mapped construct by construct
in [POLICY.md](POLICY.md).

Practitioner sources are useful here in a way academic ones are not, because
they describe what the tariffs actually do. NYISO's Class Year process, in
which a project withdrawing mid-study has its cost share reallocated to the
remaining Class Year participants, is a real instance of the treatment this
repo calls `follows_upgrade`. That treatment is not a hypothetical upper bound;
it is somebody's tariff.

---

## What this repository adds

| finding | status |
|---|---|
| Cascade magnitude at moderate group size (F1, F2) | **corroborates** Heidari 2026 by an independent method, on the real population rather than a stylized network |
| No instability at high group size | **resolves** Heidari's phase transition as an artifact of non-pro-rata redistribution, as that paper itself anticipates |
| Cluster versus serial redistribution (F3) | **new**, as far as this search found: a within-project paired comparison on real cluster membership |
| Technology-neutral rules landing unevenly (F5) | **new**, and it comes from real siting rather than a modeled technology term |
| Cost causes withdrawal | **superseded** by NBER 31946, which measures it; track 5 reports an inversion instead and says so |
| Penalty coverage of the cost shift (F12) | **new**, as far as this search found. The tiers are a number FERC chose; the harm is a number a model can compute, and nobody appears to have put them side by side |
| The reform's two instruments conflicting (F13) | **new**, and it follows from the penalty being keyed to phase rather than to harm |
| Utility-level exposure as mostly slicing noise (F11) | **new**, and negative |

## What this search did not cover

A systematic review. This was a targeted search for work on withdrawal cost
reallocation, interconnection cost allocation, and queue reform, run after the
results existed. Claims of novelty above mean "not found in that search" and
should be read that way. In particular, ISO stakeholder process materials and
state commission filings were not searched and are the most likely place for
prior analysis of penalty adequacy to be sitting.
