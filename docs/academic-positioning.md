# Academic positioning

Where this repository sits in the literature, what it adds, where it stops, and
where a paper built on it would fit. It summarizes and does not replace
[RELATED-WORK.md](../RELATED-WORK.md), which records how the search was run and
what it changed. Claim IDs refer to [FINDINGS.md](../FINDINGS.md).

## Closest work

Every work below is either already discussed in RELATED-WORK.md or was checked
by web search on 2026-11-30 at the link given.

- **Heidari, "The U.S. Interconnection Queue System: Cascading Vulnerability
  Analysis and a Resilience Engineering Framework,"** arXiv:2609.10455, 2026.
  <https://arxiv.org/pdf/2609.10455>. Same data and a related question, studied
  as network contagion of withdrawals. It measures how many further exits one
  exit sets off; this repository measures the cost multiplier on projects that
  stay. The units differ, and an earlier comparison of the two was withdrawn
  (F2). Its finding that withdrawals cluster in time is reproduced here and
  became an input to F15 and to falsification attack (j).
- **Johnston, Liu and Yang, "An Empirical Analysis of the Interconnection
  Queue,"** NBER Working Paper 31946, 2023, revised 2026.
  <https://www.nber.org/papers/w31946>. With project-level cost data it
  estimates that high interconnection cost drives withdrawal and fits a
  dynamic structural model of the queue. It supersedes this repository on that
  question; F8 reports only the coupling that would be needed to reproduce a
  published cost gap.
- **Berkeley Lab, "Queued Up"** (2025 release), <https://emp.lbl.gov/queues>,
  the source of every real quantity here, and **Seel et al., "Interconnection
  Cost Analysis in the PJM Territory,"** Berkeley Lab, 2023,
  <https://eta-publications.lbl.gov/publications/interconnection-cost-analysis-pjm>,
  one of the published cost summaries the cost model is calibrated to and
  validated against.
- **FERC Order No. 2023 and Order No. 2023-A**, summarized by FERC at
  <https://www.ferc.gov/explainer-interconnection-final-rule> and
  <https://www.ferc.gov/explainer-interconnection-final-rule-2023-A>, mapped
  construct by construct in [POLICY.md](../POLICY.md).
- **Post-reform cluster outcomes** (SPP DISIS-2024-001, PJM Transition Cycle 1,
  CAISO's forfeited-fund distributions), recorded with sources and a
  primary-or-secondary label in `data/external/evidence.csv`. These are
  validation targets, not literature.

## What this repository adds

1. **A quantified adequacy test of the Order No. 2023 withdrawal penalty**
   (F12). The stakeholder record states that penalties are meant to offset the
   harm in part; the searches in RELATED-WORK.md found no prior figure for how
   much. The result is bracketed and separates collected from delivered.
2. **A harm-keyed penalty schedule** (F14): measured as each withdrawal's
   marginal contribution, harm is flat across study phases while the rule
   escalates. This is the most robust result in the penalty track.
3. **The survivor cost cascade on the real queue population** (F1, F2, F4),
   rather than on a stylized network, under three tariff treatments, with an
   independently written second engine (track 7).
4. **Within-project paired comparison of cluster versus serial study** (F3)
   and a technology gradient produced by siting rather than by a cost term (F5).
5. **Negative and retracted results kept in view**: utility-level exposure as
   mostly slicing noise (F11), and a retracted finding left numbered (F13).
6. **Method.** Every quoted figure is regenerated and checked against the prose
   by `tools/check_claims.py`; the input workbook is pinned by SHA-256; ten
   falsification attacks are documented in
   [FALSIFICATION.md](../FALSIFICATION.md).

"New" above means not found in targeted searches, not established by a
systematic review.

## Honest limits

- **Every dollar is modeled.** The cost curve is calibrated to published
  summaries, not fitted to project-level costs, so ratios and directions are
  the output and levels are not. A tested interface exists to swap in measured
  costs (EXTENDING.md, ROADMAP item 1).
- **Allocation is bracketed, not reproduced.** No power flow model sits behind
  the distribution-factor method; three rules span the space (POLICY.md).
- **Withdrawals do not respond to cost** in this model (F8), so feedback
  cascades of the kind Heidari studies are out of scope.
- **Timing is borrowed** for four regions that report few or no withdrawal
  dates (F4, F9), and the signed share behind F12 rests on uneven agreement-date
  recording.
- **Readiness results are simulated** (F7), before post-reform outcome data
  exists.
- **The held-out cost escalation check failed**, so the repository cannot
  explain why interconnection became more expensive over time.
- **Literature coverage is targeted.** State commission proceedings, market
  monitor reports and most academic work outside the two papers above were not
  searched.

## Candidate venues

Chosen by fit to a paper on penalty adequacy (F12, F14) with the cascade (F1,
F2) as its mechanism. Scope and submission rules should be checked on each
venue's own site before submitting.

| Venue | Fit |
|---|---|
| *Energy Policy* | Evaluates a specific federal rule against its stated purpose with public data, which is this journal's core material. |
| *Utilities Policy* | Regulatory design and cost allocation for network industries; F14's flat schedule is a tariff-design argument. |
| *The Electricity Journal* | Short, practitioner-facing analysis; suits a compact version aimed at ISO/RTO and commission staff. |
| *Energy Economics* | Fits only if the modeled dollars are replaced with measured ones and the cascade is framed as an externality estimate. |
| IEEE PES General Meeting | A conference paper on the cascade mechanics and the second-engine verification, ahead of a journal version. |

A submission would be much stronger after ROADMAP item 1 (measured costs) and
item 3.3 (the signed share against Berkeley Lab's 2026 edition), since those
address the two limits a reviewer is most likely to raise.
