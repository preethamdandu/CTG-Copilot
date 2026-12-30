"""The saved reasons for the failure of version 6 are the ones in the document."""

import json

from ctg.config import repo_root
from scripts import held_causes


def test_the_document_has_the_saved_numbers() -> None:
    saved = json.loads(held_causes.OUT.read_text())
    text = (repo_root() / "docs" / "expert_versions.md").read_text()
    old, new = saved["present"], saved["6"]
    assert sum(old.values()) == 52
    for part in (f"several falls in {new['several falls']} (present code {old['several falls']})", f"one fall in {new['one fall']} ({old['one fall']})", f"no fall in {new['no fall']} ({old['no fall']})"):
        assert part in text
