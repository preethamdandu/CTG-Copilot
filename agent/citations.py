"""Drop citations that are missing from the knowledge base or this run."""

from __future__ import annotations

from agent.schema import AssessmentDraft, RecommendedAction


def retrieved_ids_from_tool(name: str, payload: dict[str, object]) -> set[str]:
    """Collect guideline ids returned by one successful tool call."""
    if payload.get("ok") is not True:
        return set()
    found: set[str] = set()
    if name == "search_guidelines":
        entries = payload.get("entries")
        if isinstance(entries, list):
            for entry in entries:
                if isinstance(entry, dict) and isinstance(entry.get("id"), str):
                    found.add(entry["id"])
    elif name == "get_guideline":
        entry = payload.get("entry")
        if isinstance(entry, dict) and isinstance(entry.get("id"), str):
            found.add(entry["id"])
    return found


def guard_citations(
    draft: AssessmentDraft,
    *,
    retrieved_ids: set[str],
    kb_ids: set[str],
) -> tuple[AssessmentDraft, list[str]]:
    """Return the guarded draft and the ids that were dropped."""
    allowed = retrieved_ids & kb_ids
    dropped: list[str] = []

    def keep(ids: list[str]) -> list[str]:
        kept: list[str] = []
        for item in ids:
            if item in allowed:
                if item not in kept:
                    kept.append(item)
            elif item not in dropped:
                dropped.append(item)
        return kept

    citations = keep(list(draft.citations))
    actions = [
        RecommendedAction(
            action=action.action,
            urgency=action.urgency,
            guideline_ids=keep(list(action.guideline_ids)),
        )
        for action in draft.recommended_actions
    ]
    notes = draft.uncertainty_notes
    if dropped:
        notes = (
            notes.rstrip()
            + " Dropped citations that were missing from the knowledge base or were not returned by a tool in this run: "
            + ", ".join(dropped)
            + "."
        )
    guarded = draft.model_copy(
        update={
            "citations": citations,
            "recommended_actions": actions,
            "uncertainty_notes": notes,
        }
    )
    return guarded, dropped


def apply_citation_guard(
    draft: AssessmentDraft,
    *,
    retrieved_ids: set[str],
    kb_ids: set[str],
) -> AssessmentDraft:
    """Keep a cited id only when it exists in the KB and was retrieved now.

    Dropped ids are removed from ``citations`` and from each action. The
    notes record what was dropped.
    """
    guarded, _dropped = guard_citations(
        draft, retrieved_ids=retrieved_ids, kb_ids=kb_ids
    )
    return guarded
