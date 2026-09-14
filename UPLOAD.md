# Before you push

Three things in this repository need your details, and one is a decision.

## 1. Repository URL

`pyproject.toml` still says:

```
Source = "https://github.com/OWNER/queuetax"
```

Replace `OWNER` with your GitHub username. Worth adding the same URL to
`CITATION.cff` as a `repository-code:` field, since that is what citation
tooling reads.

## 2. Attribution

`LICENSE`, `CITATION.cff` and `pyproject.toml` all carry a bare first name.
For a research repository you may want your full name, and `CITATION.cff`
supports `orcid:` and `affiliation:` if you want the citation to resolve to
you rather than to a common first name.

## 3. Continuous integration will take about twenty minutes per run

Two jobs. The fast one runs the reduced-draw pipeline and the tests in roughly
five minutes. The `claims` job runs the full pipeline, the tests again and the
claims guard, which is the part that takes the time, because documented figures
are only reproducible from a full run and the guard refuses a reduced-draw
results directory rather than reporting drifted numbers.

That is free for public repositories and billable for private ones. If you want
it cheaper, the roadmap's caching item would cut most of it, since the bulk is
track 1 and track 8 rebuilding identical study passes.

## Already handled

- the branch is `main`, matching the CI trigger and GitHub's default
- the 14 MB LBNL workbook is gitignored; `tools/fetch_data.py` retrieves it
- `results/` and `figures/` are committed, because the claims guard and the
  README depend on them
- no placeholders, absolute paths or build artifacts anywhere else
- a clean virtual environment, a PyPI install, the documented data fetch, the
  pipeline, 166 tests and the claims guard all verified end to end

## First push

```bash
git remote add origin git@github.com:YOURNAME/queuetax.git
git push -u origin main
git push origin findings-2026-09
```

The tag is what the CITATION file refers to, so push it too.
