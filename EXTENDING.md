# Building on this

QueueTax is a study, not a library, but it was built so someone else can pick
it up. This document is the handover: how it is organized, where the seams are,
and what will fight you if you change something load-bearing.

If you only read one section, read the first one. Replacing the modeled costs
is the change that upgrades every result in the repository, and there is a
tested interface for it.

---

## 1. Replace the modeled dollars

Every cost figure here is generated. The queue population, capacities,
technologies, locations, dates, statuses, cluster labels and withdrawal timing
are real; the dollars are not. Berkeley Lab's project-level interconnection
cost workbooks are public and free; they are absent only because the build
environment's network allowlist excluded the host serving them. On an ordinary
network, the whole substitution is three commands:

```bash
python tools/fetch_cost_data.py                     # PJM, MISO, SPP, NYISO
python tools/fit_observed_costs.py data/costs/*.xlsx
QUEUETAX_COST_PARAMS=data/costs/params.json python -m queuetax.run_all
```

`fit_observed_costs.py` finds the data sheet inside a workbook that also carries
documentation sheets, and warns when the table covers too little of the queue
to trust. Under the hood it uses the module below, which also works directly
with any comparable project-level cost table:

```python
from queuetax.shared import observed_costs
from queuetax.shared.data import queue_frame

costs = observed_costs.load_observed_costs("your_costs.csv")
params, report = observed_costs.fit_cost_curve(queue_frame(), costs)
print(report)                       # read this before trusting anything
observed_costs.write_params(params, "params.json")
```

```bash
QUEUETAX_COST_PARAMS=params.json python -m queuetax.run_all
```

Your table needs `entity`, `q_id` and a network upgrade cost column; common
published spellings are recognized, and anything unrecognized is named rather
than dropped silently. The join key includes the transmission provider because
LBNL queue identifiers are not unique across providers.

**What this does and does not do.** Observed costs give a level; the
counterfactual tracks need a cost function that can be evaluated at capacities
nobody observed, so the substitution fits the engineering curve to your data
rather than looking costs up. That replaces a calibration against four
published aggregates with a calibration against measured dollars in your own
population, which is a real upgrade, and it leaves the per-upgrade mobilization
term unidentified, which the report says out loud.

**Check the report, not just the parameters.** A cost table covering 3% of the
queue will still produce a confident-looking fit. `join_rate_of_queue`,
`matched_mw_share` and `r_squared` are there so that is visible.

After refitting, expect the held-out validation scorecard
(`results/validation.json`) to change, and expect
`tools/exponent_robustness.py` to become more interesting, since the exponent
would then be measured rather than assumed.

## 2. How the repository is organized

```
queuetax/shared/     the model: schema, ingest, cost synthesis, allocation
                     engine, withdrawal hazard, observed milestones, validation
queuetax/tracks/     ten tracks, one falsifiable question each
tools/               calibration, the exponent table, counts, the claims guard
results/             one JSON per track; this is what the guard verifies against
```

The dependency direction is strict: tracks import from `shared`, never from
each other, with two deliberate exceptions that are documented where they
occur (track 6 and track 10 reuse track 2's simulation rather than duplicating
it, and track 7 reuses nothing on purpose).

The pieces most likely to be useful on their own:

| you want | use |
|---|---|
| the LBNL queue in a clean schema | `shared.ingest.load_queue` |
| real withdrawal rates and timing | `shared.hazard` |
| to assign upgrade costs under a rule | `shared.cost_model.run_study` |
| the study groups without the dollars | `shared.cost_model.enumerate_groups` |
| observed queue milestones | `shared.milestones` |

`shared.ingest` and `shared.hazard` contain no modeled dollars at all and can
be lifted for work that has nothing to do with cost allocation.

## 3. Add a track

A track is a module with a `run(df)` that returns a JSON-serializable dict.
The contract is small on purpose:

1. write `queuetax/tracks/trackN_yourquestion.py`, with the question stated in
   the module docstring, along with what is real, what is modeled, and what the
   track cannot say
2. wire it into `queuetax/run_all.py`
3. add tests in `tests/`
4. add any figure you quote to `check_claims.py`

Step 4 is not optional decoration. A number in prose that no code recomputes is
a number that will silently stop being true; this repository has a retracted
claim in its history that survived exactly that way.

## 4. What will fight you, and why

These are deliberate. If one blocks a change you believe in, the right move is
to argue with it in a commit message, not to disable it.

- **The claims guard** (`tools/check_claims.py`) fails if a documented figure
  drifts, if a required caveat is deleted, or if an overclaiming phrase appears
  outside a scoped blockquote. It caught the author twice.
- **Neutrality tests** permute the technology and outcome columns and assert
  that not a dollar moves. The cost model must stay blind to both, or tracks 4
  and 5 are measuring an assumption.
- **The run-mode marker.** Documented figures only reproduce from a full
  pipeline run, so the guard refuses a `--quick` results directory rather than
  reporting drifted numbers, and a few tests skip themselves there.
- **The independent engine** (track 7) reimplements the cascade with no shared
  allocation code and must agree within 3%. If you change the allocation math
  in one place and not the other, this is what tells you.
- **The falsification harness** (track 8) re-runs the headlines under ten
  adversarial choices. Adding an assumption without adding a sweep for it is
  how the repository's one retracted claim happened.

## 5. Where the open questions are

[ROADMAP.md](ROADMAP.md) is ordered by how much each item would change what the
repository can claim. The first four are the real ones:

1. real project-level cost data, which section 1 above is built for
2. the two published facts the cost model still misses, one of which already
   forced a claim into a range
3. why interconnection costs rose, which this model actively cannot explain and
   says so
4. a better electrical locus than transmission provider plus county, which sets
   the reach of every result here

[RELATED-WORK.md](RELATED-WORK.md) says which findings are new, which
corroborate other work, and which are superseded by studies with better data.
[POLICY.md](POLICY.md) maps every modeled construct to the regulation it stands
for. Both were written after the results, and both changed the results when
they were.

## 6. Reproducing what is published here

```bash
pip install -e ".[dev]"
python tools/fetch_data.py                      # pinned workbook, SHA-256 checked
python -m queuetax.run_all                      # about twenty-five minutes
python tools/exponent_robustness.py 0.70 0.90
python tools/anchor_sensitivity.py
python tools/collect_meta.py
pytest -q
python tools/check_claims.py
```

`./verify.sh` does all of it in a throwaway virtual environment, which is how
the published numbers were last checked.

## 7. Running on a different queue release

Berkeley Lab publishes a new "Queued Up" release every year, and the 2026
edition records agreement dates far more completely than the one used here,
which is what roadmap item 3.3 needs. To run on it, point `QUEUETAX_DATA` at
the workbook and run the pipeline. Three things then happen by design:

- the run records the new file's SHA-256 in `results/run_mode.json`, and warns
  that it is not the pinned file;
- the frame cache rebuilds, because its key includes the workbook's digest;
- `tools/check_claims.py` refuses to verify the documented figures, because
  they describe the pinned file, not yours.

That refusal is the point: a different release is a different study. Check the
new file's column names against `queuetax/shared/ingest.py` first, since
Berkeley Lab renames columns between releases. To adopt a new release as this
repository's input, change `data/queue_source.json` in the same commit as a
full pipeline run and the document updates the guard asks for.
