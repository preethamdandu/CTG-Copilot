"""Compare the evidence a v5 answer lists with the values the tools returned. Report only.

Nothing here changes a category, retries a record, or fails a row.

An item matches when its field was returned and its value equals the returned value, or
equals it after rounding to the decimals the model wrote. A nonzero value written as 0
does not match.
"""

from __future__ import annotations

from collections import Counter
from decimal import Decimal, InvalidOperation
from typing import Any

from agent.mcp_tools import TOOL_ALLOW_LISTS


def _leaves(value: Any, path: str = "") -> list[tuple[str, Any]]:
    """Every scalar with its dotted path. List items share the path of their list."""
    if isinstance(value, dict):
        return [leaf for k, v in value.items() for leaf in _leaves(v, f"{path}.{k}" if path else str(k))]
    if isinstance(value, list):
        return [leaf for item in value for leaf in _leaves(item, path)]
    return [(path, value)]


def returned_values(row: dict[str, Any]) -> dict[str, list[Any]]:
    """Returned values by field name, by dotted path, and by tool name plus path."""
    from evals.score_dev_run import sent_results

    found: dict[str, list[Any]] = {}
    for tool in TOOL_ALLOW_LISTS:
        for body in sent_results(row, tool):
            for path, value in _leaves(body):
                for name in {path, path.rsplit(".", 1)[-1], f"{tool}.{path}"}:
                    found.setdefault(name, []).append(value)
    return found


def _number(value: Any) -> Decimal | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = Decimal(str(value).strip())
    except InvalidOperation:
        return None
    return number if number.is_finite() else None


def _compare(claimed: Any, returned: Any) -> str | None:
    """``exact``, ``rounded``, or None."""
    a, b = _number(claimed), _number(returned)
    if a is None or b is None:
        return "exact" if type(claimed) is type(returned) and claimed == returned else None
    if a == b:
        return "exact"
    if a == 0:
        return None
    step = Decimal(1).scaleb(min(int(a.as_tuple().exponent), 0))
    return "rounded" if abs(a - b) <= step / 2 else None


def check_evidence(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Count evidence items that do not match any returned value, over the completed v5 rows."""
    outcomes: Counter[str] = Counter()
    mismatches = []
    answered = [row for row in rows if row["status"] == "completed" and "model_answer" in row]
    for row in answered:
        returned = returned_values(row)
        for category, sides in row["model_answer"]["evidence"].items():
            for side, items in sides.items():
                for item in items:
                    field, value = item["field"], item["value"]
                    values = returned.get(field.strip().strip("`"))
                    kinds = {_compare(value, v) for v in values or []} - {None}
                    if kinds:
                        outcomes["exact" if "exact" in kinds else "rounded"] += 1
                        continue
                    problem = "field_not_returned" if values is None else "value_differs"
                    outcomes[problem] += 1
                    mismatches.append(
                        {
                            "record_id": row["record_id"],
                            "category": category,
                            "side": side,
                            "field": field,
                            "value": value,
                            "returned": None if values is None else values[:3],
                            "problem": problem,
                        }
                    )
    n_items = sum(outcomes.values())
    return {
        "n_records": len(answered),
        "n_items": n_items,
        "n_exact": outcomes["exact"],
        "n_rounded": outcomes["rounded"],
        "n_mismatched": len(mismatches),
        "mismatch_rate": len(mismatches) / n_items if n_items else None,
        "by_problem": {name: outcomes[name] for name in ("value_differs", "field_not_returned")},
        "n_records_with_mismatch": len({m["record_id"] for m in mismatches}),
        "mismatches": mismatches,
    }
