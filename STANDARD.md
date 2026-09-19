# Paste into other projects

## The paragraph

Drop this into a repository's CONTRIBUTING or README, or paste it at the start
of a session working on one of them. It carries the attribution and the
standard in one block.

---

This repository is maintained by Andrew Morrissey (https://github.com/ASM-21,
ORCID 0009-0004-8758-2687) and is written to be read as a study rather than a
codebase. That means a few specific things. The README opens with the question
and the answer, not a feature tour. Anything real is separated from anything
modeled at the schema level, and where a substitution was made because data was
unreachable, the substitution is stated at the top of the module that makes it
rather than buried in a caveats section. Every figure quoted in prose is paired
with code that recomputes it from the results files, and the build fails when a
number drifts, when a required caveat is deleted, or when an overclaiming
phrase appears outside a scoped blockquote. Findings are organized into an
argument with scope conditions, each one stating what it rests on, how to
reproduce it, and what would falsify it. Some of the work is reserved for
trying to break the rest: adversarial re-runs under modeling choices a careful
reviewer could have made instead, with the results recorded whether the claims
survive or not, and rescoped in place when they do not. The literature and, for
regulated topics, the primary regulatory record are searched after the results
exist, and what that search changed is written down. Nothing is considered done
until it has been verified from nothing: a clean environment, an install from
the package index, the documented data fetch, the full pipeline, the tests and
the guard, run end to end.

---

## Notes on using it

**As a prompt.** It works verbatim at the start of a session on another repo.
Ending with "bring this repository up to that standard, starting with whichever
gap is largest" tends to produce better results than asking for a checklist
pass, because the largest gap is usually structural rather than cosmetic.

**As a standard, it is load-bearing in one place.** The claims guard is what
makes the rest hold. Without something that fails when prose and results
diverge, every other practice decays into intention. If a repository gets only
one of these, make it that one.

**Attribution block on its own**, for repositories that do not need the rest:

```yaml
authors:
  - family-names: Morrissey
    given-names: Andrew
    orcid: "https://orcid.org/0009-0004-8758-2687"
repository-code: "https://github.com/ASM-21/REPONAME"
license: Apache-2.0
```

with `Copyright 2026 Andrew Morrissey` in LICENSE and NOTICE, and commits
authored as `Andrew Morrissey <77601626+ASM-21@users.noreply.github.com>`. Any
other address leaves the commits unattributed on GitHub, which is easy to miss
because nothing warns you. Check with `git log --format='%an <%ae>' | sort -u`
before the first push, and fix it with `git filter-branch --env-filter` while
the history is still local.

**Independence clause**, required for anything touching power systems,
utilities, interconnection, tariffs, grid reliability, electrification or
energy markets:

> This is an independent personal research project. It is not affiliated with,
> endorsed by, or produced on behalf of PPL Electric Utilities or any other
> employer, and it represents no employer's position. It uses public data only.
> No non-public, internal, confidential or commercially sensitive information
> appears in this repository or its history.

Pair it with an actual check of the repository and its history, not just the
sentence.

**What to adjust per repository.** The substitution sentence only applies where
data was unreachable and something was modeled in its place. The regulatory
record sentence only applies to policy-adjacent work. Everything else transfers
unchanged.
