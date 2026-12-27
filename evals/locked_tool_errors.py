"""Count tool error types while building the locked records' payloads. Build-only.

Prints error types and counts. No record id, feature, trace, or label is printed,
no model is called, and nothing is scored or saved.
"""

from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import partial

from evals.check_locked_payloads import eligible_locked_ids
from mcp_server import server


def errors_for(record_id: str, version: str) -> list[str]:
    server.current_input_version = lambda: version
    found = []
    for name in ("get_record", "compute_features", "predict_risk"):
        payload = getattr(server, name)(record_id)
        if payload.get("ok") is not True:
            found.append(f"{name}: {payload.get('error')}".replace(record_id, "<id>"))
    return found


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-version", default="inputs-4")
    version = parser.parse_args().input_version
    ids = eligible_locked_ids()
    with ProcessPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(partial(errors_for, version=version), ids, chunksize=8))
    print(f"{version}: records {len(ids)}, records with a tool error {sum(bool(r) for r in results)}")
    for kind, count in Counter(e for r in results for e in r).most_common():
        print(f"{count}  {kind}")


if __name__ == "__main__":
    main()
