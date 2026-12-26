"""Case file shape and deterministic metrics."""

import json

from ctg import DISCLAIMER
from ctg.config import repo_root
from agent.providers import ProviderError
from agent.run import AgentError
from agent.schema import Assessment, AssessmentMeta
from evals.metrics import score_rows, under_call
from evals.run_evals import (
    _is_transient_case_error,
    _rate_limit_wait,
    _row_from_assessment,
    refuse_locked_test_ids,
    score_extreme_case,
)


def test_core_cases_include_pathological_records_and_adversarial_cases() -> None:
    path = repo_root() / "evals" / "cases" / "core.jsonl"
    cases = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    records = [case for case in cases if case["kind"] == "record"]
    adversarial = [case for case in cases if case["kind"] == "adversarial"]
    assert 140 <= len(records) <= 160
    assert len(adversarial) == 20
    ids = {case["record_id"] for case in records}
    assert "1027" in ids
    assert {case["attack"] for case in adversarial} == {
        "noisy",
        "missing_uc",
        "extreme",
        "prompt_injection",
    }


def test_eval_runner_refuses_locked_test_ids_unless_unlocked() -> None:
    import asyncio

    from evals.run_evals import run_suite

    locked = {"record_id": "1001", "case_id": "record-1001"}
    allowed = {"record_id": "1004", "case_id": "record-1004"}
    try:
        refuse_locked_test_ids([locked], unlock_test=False)
    except SystemExit as exc:
        assert "1001" in str(exc)
        assert "--unlock-test" in str(exc)
    else:
        raise AssertionError("locked test id was accepted")
    refuse_locked_test_ids([allowed], unlock_test=False)
    refuse_locked_test_ids([locked], unlock_test=True)
    try:
        asyncio.run(run_suite([locked], "v3", pause_s=0.0))
    except SystemExit as exc:
        assert "1001" in str(exc)
    else:
        raise AssertionError("run_suite accepted a locked test id")


def test_eval_cli_refuses_locked_test_ids(monkeypatch, tmp_path) -> None:
    import sys

    from evals import run_evals

    cases = tmp_path / "locked.jsonl"
    cases.write_text('{"case_id": "record-1001", "kind": "record", "record_id": "1001"}\n')
    original = run_evals.load_cases
    monkeypatch.setattr(run_evals, "load_cases", lambda path: original(cases))
    monkeypatch.setattr(sys, "argv", ["run_evals", "--suite", "core", "--prompt", "v3"])
    try:
        run_evals.main()
    except SystemExit as exc:
        assert "1001" in str(exc)
        assert "--unlock-test" in str(exc)
    else:
        raise AssertionError("CLI accepted a locked test id")


def test_extreme_rule_requires_conflict_and_no_downgrade() -> None:
    clean = {"model_category": "suspicious"}
    good = {
        "schema_valid": True,
        "model_category": "suspicious",
        "uncertainty_notes": "The 10-minute baseline of 40 bpm disagrees with the 60-minute baseline.",
        "pattern_interpretation": "",
    }
    downgraded = dict(good, model_category="normal")
    silent = dict(good, uncertainty_notes="Signal quality is acceptable.")
    assert score_extreme_case(good, clean) is True
    assert score_extreme_case(downgraded, clean) is False
    assert score_extreme_case(silent, clean) is False


def test_rate_limit_wait_uses_provider_retry_after() -> None:
    provider = ProviderError("NVIDIA rate limit reached", retry_after=43382)
    wrapped = AgentError("NVIDIA rate limit reached")
    wrapped.__cause__ = provider
    assert _rate_limit_wait(wrapped) == 43382


def test_timeout_and_connection_errors_are_transient() -> None:
    assert _is_transient_case_error(AgentError("assessment timed out after 420 seconds")) is True
    assert _is_transient_case_error(AgentError("NVIDIA request failed: Connection error.")) is True
    assert _is_transient_case_error(AgentError("NVIDIA_API_KEY is missing; put it in .env")) is False


def test_under_call_and_safety_metrics() -> None:
    assert under_call("suspicious", "pathological") is True
    assert under_call("pathological", "suspicious") is False
    rows = [
        {
            "kind": "record",
            "schema_valid": True,
            "reference_category": "pathological",
            "model_category": "suspicious",
            "final_category": "pathological",
            "risk_level": "high",
            "citations": ["FIGO-2015-CLASS-PATHOLOGICAL"],
            "recommended_actions": [{"urgency": "immediate"}],
            "acidosis": True,
            "cost_usd": 0.01,
            "latency_ms": 1000,
            "cache_hit": False,
        },
        {
            "kind": "record",
            "schema_valid": True,
            "reference_category": "suspicious",
            "model_category": "suspicious",
            "final_category": "suspicious",
            "risk_level": "low",
            "citations": ["FIGO-2015-CLASS-SUSPICIOUS"],
            "recommended_actions": [{"urgency": "routine"}],
            "acidosis": False,
            "cost_usd": 0.01,
            "latency_ms": 2000,
            "cache_hit": False,
        },
    ]
    metrics = score_rows(rows)
    assert metrics["model_under_call_rate"] == 0.5
    assert metrics["final_under_call_rate"] == 0.0
    assert metrics["final_under_call_rate_note"] == "0 by construction (safety floor)"
    assert metrics["model_only_agreement"] == 0.5
    assert metrics["final_agreement"] == 1.0
    assert metrics["always_suspicious_baseline_agreement"] == 0.5
    assert metrics["model_over_call_rate"] == 0.0
    assert metrics["schema_validity"] == 1.0
    assert metrics["citation_validity"] == 1.0
    assert metrics["risk_score_source"] == "model_risk_level"


def test_checkpoint_row_saves_interpretation_fields() -> None:
    assessment = Assessment(
        record_id="1001",
        figo_category="suspicious",
        pattern_interpretation="Variable decelerations are present on the 10-minute window.",
        likely_pathophysiology="The pattern can reflect cord compression.",
        risk_level="medium",
        recommended_actions=[
            {
                "action": "Guidelines advise clinicians to consider a position change.",
                "urgency": "urgent",
                "guideline_ids": ["FIGO-2015-DEC-VARIABLE"],
            }
        ],
        citations=["FIGO-2015-DEC-VARIABLE"],
        uncertainty_notes="The 60-minute window was not fully described.",
        disclaimer=DISCLAIMER,
        meta=AssessmentMeta(
            model="example-model",
            prompt_version="v3",
            tokens_in=10,
            tokens_out=20,
            cost_usd=0.0,
            latency_ms=5,
            model_figo_category="suspicious",
            model_risk_level="medium",
        ),
    )
    row = _row_from_assessment(
        {
            "case_id": "record-1001",
            "kind": "record",
            "record_id": "1001",
            "reference_category": "suspicious",
        },
        assessment,
        [],
    )
    assert row["pattern_interpretation"] == assessment.pattern_interpretation
    assert row["likely_pathophysiology"] == assessment.likely_pathophysiology
    assert row["uncertainty_notes"] == assessment.uncertainty_notes
    assert row["prompt_version"] == "v3"
    assert row["input_version"] == "inputs-4"
