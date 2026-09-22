"""Download Berkeley Lab's project-level interconnection cost workbooks.

These are the files that would replace this repository's modeled dollars. They
are public, free, and published on the same page as the technical briefs the
cost model is calibrated against. They are NOT bundled here, and QueueTax ships
with modeled costs, for one reason only: the environment this repository was
built in restricts outbound network access to an allowlist, and
eta-publications.lbl.gov is not on it. The proxy's own message is

    Host not in allowlist: eta-publications.lbl.gov

which is a property of that sandbox, not of Berkeley Lab. From an ordinary
machine these should download in a few seconds.

    python tools/fetch_cost_data.py            # all of them
    python tools/fetch_cost_data.py pjm miso   # a subset

Then fit the cost curve to them and re-run everything on measured dollars:

    python tools/fit_observed_costs.py data/costs/pjm_costs_2022_clean_data.xlsx
    QUEUETAX_COST_PARAMS=data/costs/params.json python -m queuetax.run_all

Coverage, from the briefs: PJM about 86% of unique generators requesting
interconnection 2000-2022; MISO about 50% of projects 2010-2020; SPP 845
projects with studies performed 2002-2023; NYISO at least 43% of new generation
and storage 2003-2019. Berkeley Lab also publishes an ISO-NE brief and, as of
February 2026, an analysis of several non-ISO balancing authorities covering
2020-2024; both are indexed at https://emp.lbl.gov/interconnection_costs and
can be added to REGIONS below.

Read the briefs before the data. Berkeley Lab is explicit that reported costs
are drawn from a sequence of studies and should be read as preliminary
estimates rather than final settled amounts, that withdrawn projects generally
do not pay the quoted amounts, and that realized costs for completed projects
may exceed what is reported.
"""

from __future__ import annotations

import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "data" / "costs"
BASE = "https://eta-publications.lbl.gov/sites/default/files/"

#: Region -> published data file name, taken from each brief's publication page.
REGIONS = {
    "pjm": "pjm_costs_2022_clean_data.xlsx",
    "miso": "miso_costs_2021_clean_data.xlsx",
    "spp": "spp_costs_2023_clean_data.xlsx",
    "nyiso": "nyiso_2022_final_data_cleaned_publication_vfinal.xlsx",
}

PUBLICATION_PAGES = {
    "pjm": "https://emp.lbl.gov/publications/interconnection-cost-analysis-pjm",
    "miso": "https://emp.lbl.gov/publications/generator-interconnection-cost",
    "spp": "https://emp.lbl.gov/publications/generator-interconnection-cost-0",
    "nyiso": "https://emp.lbl.gov/publications/interconnection-cost-analysis-nyiso",
}


def fetch(region: str) -> Path | None:
    name = REGIONS[region]
    target = DEST / name
    if target.exists():
        print(f"{region}: already present ({target.relative_to(ROOT)})")
        return target
    url = BASE + name
    print(f"{region}: downloading {url}")
    try:
        with urllib.request.urlopen(url, timeout=180) as response:
            payload = response.read()
    except urllib.error.URLError as err:
        print(f"{region}: FAILED ({err})", file=sys.stderr)
        print(
            f"    If this says the host is not in an allowlist, that is your "
            f"network, not Berkeley Lab. Download it by hand from "
            f"{PUBLICATION_PAGES[region]} and drop it in "
            f"{DEST.relative_to(ROOT)}/.",
            file=sys.stderr,
        )
        return None
    DEST.mkdir(parents=True, exist_ok=True)
    target.write_bytes(payload)
    print(f"{region}: wrote {target.relative_to(ROOT)} ({len(payload) / 1e6:.1f} MB)")
    return target


def main(argv: list[str] | None = None) -> int:
    wanted = [a.lower() for a in (argv or sys.argv[1:])] or list(REGIONS)
    unknown = [w for w in wanted if w not in REGIONS]
    if unknown:
        print(f"unknown region(s) {unknown}; choose from {list(REGIONS)}", file=sys.stderr)
        return 2
    results = [fetch(region) for region in wanted]
    ok = [r for r in results if r is not None]
    print(f"\n{len(ok)} of {len(wanted)} file(s) available in {DEST.relative_to(ROOT)}")
    if not ok:
        return 1
    print("next: python tools/fit_observed_costs.py " + " ".join(str(p) for p in ok))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
