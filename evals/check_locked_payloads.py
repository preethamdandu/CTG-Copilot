"""Build the locked records' payloads and run the leak guard. Prints counts only.

Build-only: no model is called, no prediction is made, nothing is scored or saved.
"""

from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor

from agent.case_ids import public_case_id, rewrite_ids
from agent.mcp_tools import sanitize_tool_result
from agent.run import load_prompt
from ctg.annotations import annotation_path, consensus_table, load_annotations
from ctg.config import load_config, repo_root
from ctg.load import load_record
from evals.payload_guard import PayloadLeak, check_payload
from evals.run_evals import locked_test_ids
from kb.retrieve import load_guidelines
from mcp_server.server import compute_features, get_guideline, get_record, predict_risk


def eligible_locked_ids() -> list[str]:
    raw = repo_root() / load_config()["data"]["raw_dir"]
    table = consensus_table(load_annotations(annotation_path(raw)))
    return [
        record_id
        for record_id in sorted(locked_test_ids())
        if load_record(raw / record_id).metadata.get("pos_ii_stage_sample") != -1
        and table[record_id]["eval_step2"]["consensus"] != "no consensus"
    ]


def check_one(record_id: str) -> tuple[bool, bool]:
    """Return (leak guard passed, every tool payload was built without an error)."""
    case_id = public_case_id(record_id)
    payloads = [
        sanitize_tool_result("get_record", get_record(record_id)),
        sanitize_tool_result("compute_features", compute_features(record_id)),
        sanitize_tool_result("predict_risk", predict_risk(record_id)),
    ]
    payloads += [
        sanitize_tool_result("get_guideline", get_guideline(entry["id"])) for entry in load_guidelines()
    ]
    built = all(payload.get("ok") is True for payload in payloads)
    try:
        check_payload(load_prompt("v4"), record_id=record_id, case_id=case_id)
        check_payload(f"Assess case {case_id}.", record_id=record_id, case_id=case_id)
        for payload in payloads:
            check_payload(rewrite_ids(payload, {record_id: case_id}), record_id=record_id, case_id=case_id)
    except PayloadLeak:
        return False, built
    return True, built


def main() -> None:
    ids = eligible_locked_ids()
    with ProcessPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(check_one, ids, chunksize=16))
    passed = sum(ok for ok, _built in results)
    built = sum(ok for _passed, ok in results)
    print(f"records {len(ids)}")
    print(f"leak guard: pass {passed}, fail {len(ids) - passed}")
    print(f"all payloads built without a tool error: pass {built}, fail {len(ids) - built}")


if __name__ == "__main__":
    main()
