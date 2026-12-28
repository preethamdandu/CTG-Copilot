"""Pos. II.st. = -1 is not the same set as records 2001-2046."""

from pathlib import Path

import pytest

from ctg.config import load_config, repo_root


@pytest.mark.locked_records
@pytest.mark.sealed_half_b
def test_missing_stage_two_position_is_not_exactly_2001_to_2046() -> None:
    raw = repo_root() / load_config()["data"]["raw_dir"]
    missing = []
    cesarean_block_with_pos = []
    for header in sorted(raw.glob("*.hea")):
        pos = None
        for line in header.read_text().splitlines():
            if "Pos. II.st." in line:
                pos = int(line.split()[-1])
        if pos == -1:
            missing.append(header.stem)
        elif 2001 <= int(header.stem) <= 2046:
            cesarean_block_with_pos.append(header.stem)
    assert len(missing) == 46
    assert missing != [str(i) for i in range(2001, 2047)]
    assert {"1162", "1274", "1356", "1408"} <= set(missing)
    assert cesarean_block_with_pos == ["2011", "2013", "2042", "2043"]
