"""Download the public CTU-UHB database from PhysioNet."""

from __future__ import annotations

from pathlib import Path

import wfdb

from ctg.config import load_config

DATABASE_NAME = "ctu-uhb-ctgdb"
EXPECTED_RECORD_COUNT = 552


def remote_record_ids(database: str = DATABASE_NAME) -> list[str]:
    """Return record ids published for ``database`` (requires network)."""
    return [str(record_id) for record_id in wfdb.list_records(database)]


def local_record_ids(dest: Path | str) -> list[str]:
    """Return sorted ids that have both a ``.hea`` and a ``.dat`` file in ``dest``."""
    root = Path(dest)
    if not root.is_dir():
        return []
    ids = []
    for header in root.glob("*.hea"):
        if header.with_suffix(".dat").is_file():
            ids.append(header.stem)
    return sorted(ids)


def record_is_present(dest: Path, record_id: str) -> bool:
    """True when both the header and the signal file exist."""
    return (dest / f"{record_id}.hea").is_file() and (dest / f"{record_id}.dat").is_file()


def download_database(
    dest: Path | str,
    database: str = DATABASE_NAME,
    expected_count: int = EXPECTED_RECORD_COUNT,
) -> list[str]:
    """Download WFDB records into ``dest``.

    Records that already have both ``.hea`` and ``.dat`` are left untouched,
    so running the function again does not re-download them.

    Parameters
    ----------
    dest:
        Directory for the WFDB files.
    database:
        PhysioNet database name.
    expected_count:
        Required length of the remote record list. CTU-UHB 1.0.0 has 552.

    Returns
    -------
    list[str]
        Sorted local record ids after the download.
    """
    root = Path(dest)
    root.mkdir(parents=True, exist_ok=True)
    already = local_record_ids(root)
    if len(already) == expected_count:
        return already
    remote = remote_record_ids(database)
    if len(remote) != expected_count:
        raise RuntimeError(
            f"{database} listed {len(remote)} records; expected {expected_count}"
        )
    missing = [record_id for record_id in remote if not record_is_present(root, record_id)]
    if missing:
        wfdb.dl_database(database, dl_dir=str(root), records=missing, keep_subdirs=False)
    still_missing = [record_id for record_id in remote if not record_is_present(root, record_id)]
    if still_missing:
        preview = ", ".join(still_missing[:8])
        raise RuntimeError(
            f"{len(still_missing)} records still missing under {root}: {preview}"
        )
    return local_record_ids(root)


def main() -> None:
    """Download the database into the path from config.yaml."""
    config = load_config()
    data = config["data"]
    dest = Path(data["raw_dir"])
    if not dest.is_absolute():
        from ctg.config import repo_root

        dest = repo_root() / dest
    ids = download_database(
        dest,
        database=str(data["database"]),
        expected_count=int(data["expected_records"]),
    )
    print(f"records={len(ids)} dir={dest}")
