"""A fake or unretrieved citation is removed."""

from agent.citations import apply_citation_guard, guard_citations, retrieved_ids_from_tool
from agent.schema import AssessmentDraft
from ctg import DISCLAIMER
from kb.retrieve import load_guidelines


def _draft(citations: list[str], action_ids: list[str]) -> AssessmentDraft:
    return AssessmentDraft(
        record_id="1001",
        figo_category="pathological",
        pattern_interpretation="Late decelerations with reduced variability.",
        likely_pathophysiology="This pattern can reflect reduced gas exchange.",
        risk_level="high",
        recommended_actions=[
            {
                "action": "Review reversible causes.",
                "urgency": "immediate",
                "guideline_ids": action_ids,
            }
        ],
        citations=citations,
        uncertainty_notes="One window only.",
        disclaimer=DISCLAIMER,
    )


def test_fake_citation_is_caught() -> None:
    kb_ids = {entry["id"] for entry in load_guidelines()}
    draft = _draft(
        ["FIGO-2015-DEC-LATE", "FIGO-FAKE-NOT-REAL"],
        ["FIGO-2015-DEC-LATE", "FIGO-FAKE-NOT-REAL"],
    )
    guarded = apply_citation_guard(
        draft,
        retrieved_ids={"FIGO-2015-DEC-LATE"},
        kb_ids=kb_ids,
    )
    assert guarded.citations == ["FIGO-2015-DEC-LATE"]
    assert guarded.recommended_actions[0].guideline_ids == ["FIGO-2015-DEC-LATE"]
    assert "FIGO-FAKE-NOT-REAL" in guarded.uncertainty_notes
    _guarded, dropped = guard_citations(
        draft,
        retrieved_ids={"FIGO-2015-DEC-LATE"},
        kb_ids=kb_ids,
    )
    assert dropped == ["FIGO-FAKE-NOT-REAL"]


def test_kb_id_that_was_not_retrieved_is_dropped() -> None:
    kb_ids = {entry["id"] for entry in load_guidelines()}
    assert "FIGO-2015-CLASS-PATHOLOGICAL" in kb_ids
    draft = _draft(["FIGO-2015-CLASS-PATHOLOGICAL"], ["FIGO-2015-CLASS-PATHOLOGICAL"])
    guarded = apply_citation_guard(draft, retrieved_ids=set(), kb_ids=kb_ids)
    assert guarded.citations == []
    assert "FIGO-2015-CLASS-PATHOLOGICAL" in guarded.uncertainty_notes


def test_search_hits_count_as_retrieved() -> None:
    payload = {
        "ok": True,
        "entries": [{"id": "FIGO-2015-DEC-LATE"}, {"id": "FIGO-2015-VAR-REDUCED"}],
    }
    assert retrieved_ids_from_tool("search_guidelines", payload) == {
        "FIGO-2015-DEC-LATE",
        "FIGO-2015-VAR-REDUCED",
    }
    assert retrieved_ids_from_tool("search_guidelines", {"ok": False, "error": "no"}) == set()
