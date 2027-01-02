"""Checks for the standalone current-source baseline regression diagnostic."""
import pytest

from transfer import baseline_quality as bq
from transfer.experiment import FROZEN, SOURCE as FROZEN_EXPERIMENT_SOURCE
from transfer.quality import MUTANTS


def test_reuses_frozen_mutant_set_and_tracks_distinct_source_hashes():
    assert bq.FROZEN_SOURCE == FROZEN_EXPERIMENT_SOURCE
    assert bq.lf_sha256(bq.FROZEN_SOURCE) == FROZEN[FROZEN_EXPERIMENT_SOURCE]
    assert bq.CURRENT_SOURCE != bq.FROZEN_SOURCE
    assert bq.lf_sha256(bq.CURRENT_SOURCE) != bq.lf_sha256(bq.FROZEN_SOURCE)
    assert set(MUTANTS) == {
        "ignore_candidate_failure",
        "ignore_baseline_test_regression",
        "reverse_lost_lines",
        "reverse_lost_branches",
        "require_both_gains",
    }


def test_summarize_counts_only_valid_mutant_outcomes():
    results = {"original": {"status": "survived"}}
    for name in MUTANTS:
        results[name] = {"status": "detected" if name != "require_both_gains" else "survived"}
    assert bq.summarize(results) == {
        "detected": 4,
        "survived": 1,
        "invalid": 0,
        "total_mutants": 5,
        "score": "4/5",
    }


def test_summarize_fails_closed_on_invalid_or_failing_original():
    broken_original = {"original": {"status": "detected"}}
    for name in MUTANTS:
        broken_original[name] = {"status": "detected"}
    with pytest.raises(RuntimeError, match="original"):
        bq.summarize(broken_original)

    with_invalid = {"original": {"status": "survived"}}
    for name in MUTANTS:
        with_invalid[name] = {"status": "invalid" if name == "reverse_lost_lines" else "detected"}
    with pytest.raises(RuntimeError, match="invalid"):
        bq.summarize(with_invalid)
