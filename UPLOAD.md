# Before you push

Three things in this repository need your details, and one is a decision.

## 1. One field left: your surname

`CITATION.cff`, `LICENSE` and `pyproject.toml` carry a given name and your
ORCID. The ORCID is what citation tooling resolves against, so this is not
broken, but `family-names:` in `CITATION.cff` is a one-line addition and worth
making before anyone cites it. An `affiliation:` field is available too.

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
- your ORCID is on the citation record
- the branch is `main`, matching the CI trigger and GitHub's default
- the 14 MB LBNL workbook is gitignored; `tools/fetch_data.py` retrieves it
- `results/` and `figures/` are committed, because the claims guard and the
  README depend on them
- no placeholders, absolute paths or build artifacts anywhere else
- a clean virtual environment, a PyPI install, the documented data fetch, the
  pipeline, 166 tests and the claims guard all verified end to end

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
