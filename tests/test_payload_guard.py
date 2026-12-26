"""The payload guard stops blocked fields and real record ids."""

import pytest

from agent.case_ids import public_case_id
from evals.payload_guard import PayloadLeak, check_payload, preflight_record


def test_guard_rejects_blocked_fields_and_real_record_ids() -> None:
    case_id = public_case_id("1004")
    check_payload({"record_id": case_id, "baseline_bpm": 140.0}, record_id="1004", case_id=case_id)
    with pytest.raises(PayloadLeak, match="ph"):
        check_payload({"ph": 7.14}, record_id="1004", case_id=case_id)
    with pytest.raises(PayloadLeak, match="1004"):
        check_payload({"record_id": "1004"}, record_id="1004", case_id=case_id)


def test_preflight_accepts_an_eligible_dev_record() -> None:
    preflight_record("1004", public_case_id("1004"))
