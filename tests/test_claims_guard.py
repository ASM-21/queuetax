"""Tests for the claims guard.

A guard nobody has watched fail is not a guard. These feed it deliberately
broken documents and assert it catches each kind of breakage: a drifted number,
a deleted caveat, and an overclaiming phrase.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("check_claims", ROOT / "tools" / "check_claims.py")
check_claims = importlib.util.module_from_spec(SPEC)
# Registering before exec: the module defines a dataclass, and dataclasses
# resolve their own module out of sys.modules while the class body runs.
sys.modules["check_claims"] = check_claims
SPEC.loader.exec_module(check_claims)


@pytest.fixture(scope="module")
def docs(results) -> dict:
    return {name: (ROOT / name).read_text() for name in check_claims.DOCS}


@pytest.fixture(scope="module")
def flat_docs(docs) -> dict:
    """The same documents with line wrapping removed.

    Claims are wrapped across lines in the real files, and continuation lines
    inside bullets carry indentation, so a test that wants to edit one has to
    use the guard's own whitespace normalizer rather than a naive newline
    replacement. The guard flattens its input the same way, which
    test_reflowing_a_paragraph_does_not_break_the_guard pins.
    """
    return {name: check_claims._flatten(text) for name, text in docs.items()}


def test_the_real_docs_pass(docs, full_run_only):
    assert check_claims.check_docs(docs) == []


def test_a_drifted_number_is_caught(flat_docs):
    broken = dict(flat_docs)
    broken["README.md"] = broken["README.md"].replace(
        "pay 1.91x their original assignment", "pay 4.20x their original assignment"
    )
    failures = check_claims.check_docs(broken)
    assert any("t2_committed" in f for f in failures)


def test_a_deleted_claim_is_caught(flat_docs):
    broken = dict(flat_docs)
    for name in broken:
        broken[name] = broken[name].replace("stranded", "set aside")
    failures = check_claims.check_docs(broken)
    assert any("t2_stranded" in f for f in failures)


def test_a_deleted_caveat_is_caught(flat_docs):
    broken = dict(flat_docs)
    for name in broken:
        broken[name] = broken[name].replace(
            "cannot be used to explain cost escalation", "explains cost escalation"
        )
    failures = check_claims.check_docs(broken)
    assert any("cannot be used to explain cost escalation" in f for f in failures)


def test_an_overclaiming_phrase_is_caught(docs):
    broken = dict(docs)
    broken["README.md"] += "\nThis result is universal and applies to any interconnection queue.\n"
    failures = check_claims.check_docs(broken)
    assert any("overclaiming" in f for f in failures)


def test_scoped_blockquotes_may_state_a_limitation(docs, full_run_only):
    """A blockquote is allowed to name the thing the repo does NOT claim."""
    ok = dict(docs)
    ok["README.md"] += "\n> No claim here is universal; nine US regions is the scope.\n"
    assert check_claims.check_docs(ok) == []


def test_reflowing_a_paragraph_does_not_break_the_guard(docs, full_run_only):
    """Whitespace is normalized, so re-wrapping prose is not a failure."""
    rewrapped = {name: text.replace("\n", " ") for name, text in docs.items()}
    assert check_claims.check_docs(rewrapped) == []


def test_every_track_result_has_at_least_one_guarded_claim(results):
    """A track whose numbers nobody quotes is a track nobody can check."""
    claims = check_claims.build_claims()
    prefixes = {c.key.split("_")[0] for c in claims}
    for track in ("t1", "t2", "t3", "t4", "t5", "t6", "t7", "t8"):
        assert track in prefixes, f"no guarded claim reads results for {track}"


def test_a_pattern_that_captures_punctuation_fails_cleanly():
    """A greedy pattern once captured '12.1.' at the end of a sentence and the
    guard died with a traceback that named no claim. It must report instead."""
    claim = check_claims.Claim("greedy", r"against ([\d.]+)", lambda: 12.1, str)
    ok, message = claim.check("dispersion is 75.9 in PJM against 12.1. Next sentence.")
    assert ok is False
    assert "not a number" in message and "tighten" in message
