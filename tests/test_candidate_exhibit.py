"""Deterministic structural and provenance checks for the staged candidate exhibit."""
import hashlib
import importlib.util
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEMO = ROOT / "coverage-demo"
CANDIDATE = DEMO / "candidate"


def _load_builder():
    spec = importlib.util.spec_from_file_location("build_candidate", DEMO / "build_candidate.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _lf_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def test_candidate_build_is_deterministic_and_matches_committed_artifacts(tmp_path):
    builder = _load_builder()
    rebuilt_manifest = builder.build_candidate(tmp_path)
    committed_manifest = json.loads((CANDIDATE / "manifest.json").read_text(encoding="utf-8"))
    assert rebuilt_manifest == committed_manifest
    assert (tmp_path / "index.html").read_bytes() == (CANDIDATE / "index.html").read_bytes()
    assert (tmp_path / "manifest.json").read_bytes() == (CANDIDATE / "manifest.json").read_bytes()


def test_live_exhibit_is_untouched_and_candidate_preserves_original_sections():
    live_html = (DEMO / "transfer-web" / "index.html").read_text(encoding="utf-8")
    cand_html = (CANDIDATE / "index.html").read_text(encoding="utf-8")

    assert 'id="baseline-followup"' not in live_html
    assert 'data-run="toy"' in cand_html
    assert 'data-run="transfer"' in cand_html
    assert 'id="quality"' in cand_html
    assert "0/5" in cand_html and "2/5" in cand_html and "4/5" in cand_html
    assert "Missed by all three: the baseline-test regression." in cand_html

    assert 'id="baseline-followup"' in cand_html
    assert "5/5" in cand_html
    assert "not directly comparable" in cand_html.lower()
    assert "not a generalized mutation score" in cand_html.lower()
    assert "1/9" in cand_html and "7/9" in cand_html

    for label in (
        "ignore_candidate_failure",
        "ignore_baseline_test_regression",
        "reverse_lost_lines",
        "reverse_lost_branches",
        "require_both_gains",
    ):
        assert label in cand_html

    # Offline self-contained HTML: no external asset URLs.
    assert not re.search(r'https?://', cand_html)


def test_manifest_hashes_match_repo_files_and_keep_distinct_source_provenance():
    manifest = json.loads((CANDIDATE / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["live_path_modified"] is False
    assert manifest["candidate_lf_sha256"] == _lf_sha256(CANDIDATE / "index.html")
    for rel_path, expected in manifest["input_lf_sha256"].items():
        assert _lf_sha256(ROOT / rel_path) == expected, rel_path

    current_hash = manifest["input_lf_sha256"]["graph/measure.py"]
    frozen_hash = manifest["input_lf_sha256"]["transfer/frozen/measure.py"]
    assert current_hash != frozen_hash
    assert manifest["historical_experiment"]["frozen_archive_lf_sha256"] == frozen_hash
    assert manifest["historical_experiment"]["scores"] == [0, 2, 4]
    assert manifest["followup_diagnostic"]["summary"] == {
        "detected": 5,
        "survived": 0,
        "invalid": 0,
        "total_mutants": 5,
        "score": "5/5",
    }
