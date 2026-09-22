# Before you push

Three things in this repository need your details, and one is a decision.

## 1. Optional: affiliation

`CITATION.cff` carries your full name and ORCID, which is everything citation
tooling needs. If you want the record to show an institution, add an
`affiliation:` line under the author entry. Note that an employer affiliation
would sit awkwardly beside the README's independence clause, so leaving it off
may be the right call here.

## 2. Continuous integration will take about twenty minutes per run

Two jobs. The fast one runs the reduced-draw pipeline and the tests in roughly
five minutes. The `claims` job runs the full pipeline, the tests again and the
claims guard, which is the part that takes the time, because documented figures
are only reproducible from a full run and the guard refuses a reduced-draw
results directory rather than reporting drifted numbers.

That is free for public repositories and billable for private ones. If you want
it cheaper, the roadmap's caching item would cut most of it, since the bulk is
track 1 and track 8 rebuilding identical study passes.

## Already handled

- repository URLs point at `github.com/ASM-21/queuetax`, in `pyproject.toml`
  and `CITATION.cff`
- the citation record carries your full name and ORCID
- every commit and the release tag are authored as
  `Andrew Morrissey <77601626+ASM-21@users.noreply.github.com>`, so GitHub will
  attribute them to your account; the repository's local git config is set to
  the same identity for anything you commit next
- the code is Apache-2.0 with `Copyright 2026 Andrew Morrissey`, and NOTICE
  carries both the Apache attribution and the Berkeley Lab data terms
- the README states that this is independent personal work, not affiliated
  with or produced on behalf of PPL Electric Utilities, using public data only;
  the tree and the full history were checked for internal, confidential or
  proprietary material and for secrets, and are clean
- the branch is `main`, matching the CI trigger and GitHub's default
- the 14 MB LBNL workbook is gitignored; `tools/fetch_data.py` retrieves it
- `results/` and `figures/` are committed, because the claims guard and the
  README depend on them
- no placeholders, absolute paths or build artifacts anywhere else
- a clean virtual environment, a PyPI install, the documented data fetch, the
  pipeline, 166 tests and the claims guard all verified end to end

## Worth doing before or right after the first push

The repository ships modeled dollars only because its build sandbox could not
reach Berkeley Lab's host. Yours can:

```bash
python tools/fetch_cost_data.py
python tools/fit_observed_costs.py data/costs/*.xlsx
```

Read the report it prints. If the join rate is healthy, that fitted curve is a
better basis for every number in the repository than the calibration it ships
with, and re-running the pipeline and the claims guard against it will show you
exactly which documented figures move. The fetched workbooks are gitignored, so
this cannot accidentally redistribute them.

## First push

```bash
git remote add origin git@github.com:ASM-21/queuetax.git
git push -u origin main
git push origin findings-2026-09
```

The tag is what the CITATION file refers to, so push it too.

Worth setting in the GitHub UI afterwards: the repository description (the
README's one-line question works), topics matching the `keywords` in
`pyproject.toml`, and Zenodo integration if you want the release to get a DOI,
which is the usual way a study like this becomes citable.
