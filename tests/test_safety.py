"""Safety floor raises category, risk, and actions together."""

from agent.safety import apply_assessment_floor, apply_safety_floor


def test_floor_raises_a_milder_category() -> None:
    assert apply_safety_floor("suspicious", "pathological") == ("pathological", True)
    assert apply_safety_floor("pathological", "suspicious") == ("pathological", False)


def test_record_1264_floor_sets_high_risk_and_an_urgent_action() -> None:
    floored = apply_assessment_floor(
        model_category="normal",
        reference_category="pathological",
        risk_level="low",
        actions=[
            {
                "action": "Continue routine monitoring.",
                "urgency": "routine",
                "guideline_ids": ["FIGO-2015-CLASS-NORMAL"],
            }
        ],
        citations=["FIGO-2015-CLASS-NORMAL"],
    )
    assert floored["figo_category"] == "pathological"
    assert floored["risk_level"] == "high"
    assert floored["model_figo_category"] == "normal"
    assert floored["model_risk_level"] == "low"
    assert floored["model_recommended_actions"][0]["urgency"] == "routine"
    assert any(action["urgency"] in {"immediate", "urgent"} for action in floored["recommended_actions"])
    added = floored["recommended_actions"][-1]
    assert added["guideline_ids"] == ["FIGO-2015-CLASS-PATHOLOGICAL"]
    assert "FIGO-2015-CLASS-PATHOLOGICAL" in floored["citations"]
    assert added["action"]


def test_floor_to_suspicious_raises_low_risk_to_medium() -> None:
    floored = apply_assessment_floor(
        model_category="normal",
        reference_category="suspicious",
        risk_level="low",
        actions=[
            {
                "action": "Continue routine monitoring.",
                "urgency": "routine",
                "guideline_ids": ["FIGO-2015-CLASS-NORMAL"],
            }
        ],
        citations=["FIGO-2015-CLASS-NORMAL"],
    )
    assert floored["figo_category"] == "suspicious"
    assert floored["risk_level"] == "medium"
    assert floored["model_risk_level"] == "low"
