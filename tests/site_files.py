"""Read the generated files of the website in web/."""

import json
from functools import cache
from typing import Any

from ctg.config import repo_root

WEB = repo_root() / "web"
RECORDS = WEB / "records"


def _body(text: str) -> Any:
    return json.loads(text[text.index("(") + 1 : text.rindex(")")])


@cache
def index() -> list[dict[str, Any]]:
    return _body((RECORDS / "index.js").read_text())


@cache
def record(record_id: str) -> dict[str, Any]:
    return _body((RECORDS / f"{record_id}.js").read_text())


def shown_ids() -> list[str]:
    return [row["record_id"] for row in index() if row["problem"] is None]
