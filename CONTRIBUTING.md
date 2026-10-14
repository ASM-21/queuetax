# Contributing

The point of this repo is that its numbers can be checked, so contributions are
judged mostly on whether they keep that true.

## Setup

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
python tools/fetch_data.py      # downloads and verifies the pinned LBNL workbook, about 14 MB
python -m queuetax.run_all      # writes results/ and figures/, ~12 min
python tools/exponent_robustness.py 0.70 0.90   # both cost-curve exponents
python tools/anchor_sensitivity.py              # both published calibration anchors
python tools/collect_meta.py    # records test and figure counts for the guard
                                # run this BEFORE pytest: the guard reads it,
                                # and the tests exercise the guard
pytest -q
python tools/check_claims.py
```

`--quick` on the runner cuts Monte Carlo draws and finishes in about five
minutes. It is for iterating, not for verifying: documented figures come from
the full pipeline, `check_claims` refuses to run against a reduced-draw
results directory, and a handful of tests that need full precision skip
themselves. CI runs both, in two jobs: a fast one for tests and a full one
that runs the pipeline, the tests again, and the claims guard.

## House rules

1. **A number in prose needs a claim in `tools/check_claims.py`.** If you add a
   figure to the README or FINDINGS and do not pair it with a check, the guard
   will not catch it when it drifts, which is how a retracted claim survives.
2. **Real and modeled stay labelled.** Anything derived from LBNL records is
   real. Anything touching `costgen` is modeled. Do not blur the two in prose,
   variable names, or figure captions.
3. **The cost model must stay blind.** It has no technology term and no outcome
   term, and two tests enforce that by permuting those columns and asserting
   not a dollar moves. Adding either would invalidate tracks 4 and 5.
4. **Headline statistics are dollar-weighted.** Means of per-group ratios are
   several times larger and are reported only in FALSIFICATION.md.
5. **Attacks that break something get written down.** If a falsification run
   breaks a claim, the claim gets rescoped in FINDINGS.md and the attack is
   recorded in FALSIFICATION.md. Do not delete the attack.
6. **New assumptions go in a config dataclass**, not inline, so they show up in
   the results JSON and can be swept by track 8.
7. **Changing the cost-curve exponent means refitting the level.**
   `shared/calibration.py` solves the scale term so a new exponent hits the same
   calibration target. Comparing exponents without that refit moves the gradient
   and the level together, and the two questions have different answers: 12.5%
   against 15.3% for the same exponent.
8. **Never widen a validation target to make it pass.** `shared/validation.py`
   holds published figures the cost model was not fitted to. Two of them fail
   today. If a change makes one pass, say why in the commit; if a change makes
   one fail, that is information, not a build break to be silenced.
9. **If a parameter is observable, measure it.** Two parameters here started as
   plausible-sounding numbers and are now solved against reported dates in
   `shared/milestones.py`. If you add one that the LBNL file can constrain,
   constrain it, and if you cannot, sweep it in track 8 and quote the result as
   a range.

For the wider picture, including how to substitute observed cost data and what
parts of the model are reusable on their own, see [EXTENDING.md](EXTENDING.md).

## Adding a track

Tracks are independent modules under `queuetax/tracks/` with a `run(df)` that
returns a JSON-serializable dict. Wire it into `queuetax/run_all.py`, add tests
in `tests/test_tracks.py`, and add its headline to `check_claims.py`.
