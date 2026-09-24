# What the model represents, and what the rule actually says

Every construct in QueueTax that stands for a piece of regulation is listed
here against the provision it represents, so a reader can check the mapping
instead of trusting it. Where the model simplifies, the simplification is named.

Sources are FERC Order No. 2023 (Improvements to Generator Interconnection
Procedures and Agreements, July 2023), Order No. 2023-A (rehearing, March
2024), FERC's own explainer of the rehearing order, and contemporaneous law
firm analyses of both. Nothing here is a legal interpretation; it is a record
of what the model was built to represent.

---

## Cluster study replaces serial study

**The rule.** Order No. 2023 makes cluster study mandatory. Transmission
providers may not process interconnection requests serially, and all customers
within a cluster hold equal queue priority. A single cluster study runs 150
days from the close of a 60-day customer engagement window, itself following a
45-day request window.

**In the model.** `run_study(method="cluster")` groups projects at a locus into
a study window and sizes one upgrade for the group's aggregate shortfall;
`method="serial"` studies each project alone and is the pre-Order-2023
counterfactual, which is what track 1 compares against.

**Simplification.** The model's cluster window is a 12-month calendar window at
a locus, not the tariff's request-and-engagement window structure. Track 1
checks that window against the cluster labels transmission providers actually
publish, and they agree to within one percentage point. Track 8 doubles it.

## Network upgrade cost allocation

**The rule.** Network upgrade costs are allocated by a "proportional impact"
method using distribution factors, so each generator pays according to its
contribution to the need for the upgrade. Shared upgrades at substations are
allocated per capita. Study costs are separate: providers may allocate between
10% and 50% of study costs per capita, the rest pro rata by MW.

**In the model.** Three rules bracket that space rather than reproducing the
distribution-factor calculation, which needs a power flow model the cost data
here could not support:

| model rule | represents |
|---|---|
| `postage_stamp` | pro rata by capacity, the socialized end |
| `participant_funded` | pay for the capacity you personally pushed past the limit, the cost-causation end |
| `hybrid` | a direct-assignment share funded by the causer, the rest socialized |

**The real method is contested, not just unmodeled.** In PJM's Order No. 2023
compliance proceeding, stakeholders argued the proportional impact method is
unclear and could assign network upgrade costs to projects with little or no
actual contribution to the underlying reliability violation; a Commissioner
concurrence in 2026 highlighted the same concern. So the gap between the
model's bracketing rules and the tariff's method is not merely a modeling
shortcut, it sits on an open question.

**Simplification, and it matters.** None of these is the distribution-factor
method. A real proportional-impact allocation would sit between the two ends,
closer to `participant_funded` for projects electrically near the constraint.
Track 4 finds the choice between them barely moves the answer inside a
saturated locus, for an arithmetic reason given in F6, which limits how much
the simplification can distort. Study cost allocation is not modeled at all.

## Restudy when a customer withdraws

**The rule.** Section 7.5(3) of the revised pro forma LGIP requires the
transmission provider to determine whether a cluster restudy is needed when one
or more customers withdraws or is deemed withdrawn. Restudies are permitted for
higher- or equally-queued withdrawals and modifications, and FERC declined to
cap how many may occur.

**In the model.** Track 2's three treatments span what can happen to a
withdrawing project's share:

| model treatment | represents |
|---|---|
| `restudy` | the upgrade is re-sized to the remaining customers and re-priced. This is the Order 2023 default and the operative case |
| `follows_upgrade` | the upgrade is already committed at its original scope and the survivors carry it. Not a hypothetical: under NYISO's Class Year process a project withdrawing mid-study has its cost share reallocated to the remaining Class Year participants |
| `sunk_stays` | survivors keep their original shares and the stranded amount falls elsewhere. The lower bound |

**Why the headline still quotes both.** The repo's most-cited number, 1.91x,
is the committed-upgrade case. Under Order 2023 the operative number is closer
to the restudy case, 1.17x. Both are reported because compliance filings vary
and because upgrades under construction cannot be restudied away.

## Withdrawal penalties

**The rule.** A withdrawal penalty is the greater of the customer's study
deposit or a tiered amount: twice actual study costs during the cluster study,
5% of assigned network upgrade costs during cluster restudy, 10% during the
facilities study, and 20% for terminating an executed agreement before
commercial operation. Penalties are not revenue for the transmission provider.
They must be used first to fund studies and restudies for the remaining
customers in the cluster, then to offset increases in those customers' network
upgrade costs, then refunded. No penalty is assessed where the withdrawal has
no material impact on another request in the same cluster, and an exemption
applies where the customer withdraws following a significant and unanticipated
increase in its own network upgrade costs. Order No. 2023-A caps a penalty at
the amount collected from interconnection customers.

**A real instance.** MISO withholds advanced withdrawal payments from
withdrawing customers and reallocates them on a pro-rata per MW basis toward
the study and network upgrade costs of the remaining projects in the study
cluster that proceed to agreement execution. That is the mechanism track 10
models, with the allocation basis the model already uses.

**In the model.** Track 10 applies the 5%, 10% and 20% tiers to the withdrawing
project's assigned network upgrade cost and compares what is collected against
the cost shift the proceeds are required to offset. Materiality is applied as
stated: a penalty is collected only where that draw actually shifted cost onto
the customers who stayed.

**How phase is assigned, and how that went wrong once.** Queue tenure against
observed milestones separates cluster restudy from the facilities study. It
does not establish the top tier, which the rule reserves for terminating an
EXECUTED agreement, because tenure past the agreement milestone is not
evidence that a project signed. An earlier version of the model treated it as
such and charged 20% to every late withdrawal. The model now charges 20% only
to the share of late withdrawals that had actually signed, measured from the
regions that report agreement dates at all, 8.0%, and the facilities-study
tier to the rest. That correction halved the headline coverage figure and
retracted a finding; FALSIFICATION.md has the record.

**The exemption, as rules.** Order No. 2023 excuses a withdrawal following a
cost increase of 25% or more after a cluster study or restudy, or 100% or more
after a facilities study, and Order No. 2023-A declined to count network
system upgrade costs toward that calculation. Because network upgrades are the
only cost that moves in this model, the rule as clarified never triggers here,
and the default applies no exemption. Two rule-based variants are reported: the
Order 2023 thresholds applied to network upgrade increases, an upper bound on
the rule's reach, and PJM's live penalty-free exit at Decision Point III, which
requires network upgrade costs to rise at least 35% and by more than $25,000
per MW. Each is evaluated at the moment a project leaves, against the members
still in the study then, so a project excused because others left first is
excused for the reason the rule intends.

**Where the money goes.** The rule routes penalty funds first to the remaining
customers' studies and restudies, then to shared network upgrades, and refunds
any remainder. Provider practice can differ from that ordering: CAISO's 2025
distribution sent 23.4% of forfeited funds to still-needed network upgrades and
the rest to its transmission revenue requirement. Track 10 reports coverage both
as collected and as delivered under that observed split.

**Simplifications.** The random-share exemption sweep from earlier versions is
kept only to show how much it overstated the rule's reach. Order No.
2023-A also clarified that penalties used to offset financial security payments
do not reduce the total network upgrade cost a provider places in rate base,
which the model does not represent. The cluster-study tier is set on study costs, which the
model does not price; withdrawals that early never enter a scoped upgrade here,
so they shift no cost and need no offset. The deposit floor and the Order
2023-A cap are not modeled, because the model has no deposit ledger; both would
push measured coverage in opposite directions. The exemption has no cost-shock
process behind it and is swept as a share of withdrawals rather than assumed.

## Readiness and queue ordering

**The rule.** Order No. 2023 replaced non-financial readiness demonstrations
with financial ones: a non-refundable application fee, a study deposit tiered
by project size, and commercial readiness deposits that escalate through the
process, reaching 20% of estimated network upgrade costs at agreement
execution. Site control requirements were retained on rehearing.

**In the model.** Track 3 does not model deposits. It asks a narrower question:
how much a readiness signal built only from information available at request
time can know about eventual withdrawal, and what re-ordering admissions on
that much signal would do. The answer, an out-of-sample AUC of 0.62, is a floor
on what a screen could achieve, not an estimate of the deposits regime.

---

## What is not represented at all

- affected system studies, and the coordination failures between neighbouring
  transmission providers that they exist to handle
- study delay penalties on transmission providers ($1,000 to $2,500 per
  business day, capped at study deposits)
- the transition process, including transitional serial studies for customers
  who already held a tendered facilities study agreement
- energy versus network resource interconnection service, which changes what
  upgrades a request triggers
- surplus interconnection service, co-location, and provisional agreements
- the heat maps Order No. 2023 requires providers to publish, which would give
  a far better locus definition than the county proxy used here
