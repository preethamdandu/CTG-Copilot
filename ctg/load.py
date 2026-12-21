"""Read CTU-UHB WFDB records and the clinical fields stored in their headers."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import wfdb

from ctg.config import load_config, repo_root
from ctg.download import local_record_ids

# PhysioNet's CTU-UHB description lists three delivery types in words
# (vaginal, operative vaginal, cesarean) and does not print the integer
# legend. In the v1.0.0 headers, every one of the 506 records in the
# published vaginal block is code 1, and every one of the 46 records in
# the cesarean block (2001–2046) is code 2. Operative vaginal deliveries
# sit in the vaginal block and share code 1. The files do not use a
# third integer.
DELIVERY_TYPE_LABELS = {1: "vaginal", 2: "cesarean"}

# Comment key (as written in the .hea file) -> column name.
_KEY_MAP = {
    "pH": "ph",
    "BDecf": "bdecf",
    "pCO2": "pco2",
    "BE": "be",
    "Apgar1": "apgar1",
    "Apgar5": "apgar5",
    "Gest. weeks": "gest_weeks",
    "Weight(g)": "weight_g",
    "Sex": "sex",
    "Age": "age",
    "Gravidity": "gravidity",
    "Parity": "parity",
    "Diabetes": "diabetes",
    "Hypertension": "hypertension",
    "Preeclampsia": "preeclampsia",
    "Liq. praecox": "liq_praecox",
    "Pyrexia": "pyrexia",
    "Meconium": "meconium",
    "Presentation": "presentation",
    "Induced": "induced",
    "I.stage": "stage1_min",
    "NoProgress": "noprogress",
    "CK/KP": "ck_kp",
    "II.stage": "stage2_min",
    "Deliv. type": "deliv_type",
    "dbID": "db_id",
    "Rec. type": "rec_type",
    "Pos. II.st.": "pos_ii_stage_sample",
    "Sig2Birth": "sig2birth",
    "NICU days": "nicu_days",
    "Seizures": "seizures",
    "HIE": "hie",
    "Intubation": "intubation",
    "Main diag.": "main_diag",
    "Other diag.": "other_diag",
}

_FLOAT_FIELDS = {"ph", "bdecf", "pco2", "be"}

TABLE_COLUMNS = [
    "record_id",
    "fs",
    "n_samples",
    "ph",
    "bdecf",
    "pco2",
    "be",
    "apgar1",
    "apgar5",
    "gest_weeks",
    "weight_g",
    "sex",
    "age",
    "gravidity",
    "parity",
    "diabetes",
    "hypertension",
    "preeclampsia",
    "liq_praecox",
    "pyrexia",
    "meconium",
    "presentation",
    "induced",
    "stage1_min",
    "noprogress",
    "ck_kp",
    "stage2_min",
    "deliv_type",
    "delivery_type",
    "db_id",
    "rec_type",
    "pos_ii_stage_sample",
    "sig2birth",
    "nicu_days",
    "seizures",
    "hie",
    "intubation",
    "main_diag",
    "other_diag",
    "header_json",
]


@dataclass(frozen=True)
class CTGRecord:
    """One CTU-UHB recording: signals plus parsed header fields."""

    record_id: str
    fs: float
    fhr: np.ndarray
    uc: np.ndarray
    metadata: dict[str, object]


def _slug(key: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", key.strip().lower()).strip("_")


def _cast(column: str, value: str) -> object:
    if column in _FLOAT_FIELDS:
        try:
            return float(value)
        except ValueError:
            return value
    if re.fullmatch(r"-?\d+", value):
        return int(value)
    try:
        return float(value)
    except ValueError:
        return value


def parse_header_comments(comments: list[str]) -> dict[str, object]:
    """Parse CTU-UHB header comments into a flat dictionary.

    Each clinical field is a line such as ``pH 7.14`` or ``Gest. weeks 37``
    (a leading ``#`` is accepted). The last token is the value. Banner lines
    that start with ``-`` are skipped. ``deliv_type`` is also stored as
    ``delivery_type`` using :data:`DELIVERY_TYPE_LABELS`. Sex, presentation,
    and recording-type stay as the header integers: the files do not include
    a legend for those codes.

    Parameters
    ----------
    comments:
        Comment strings from a WFDB header.
    """
    raw: dict[str, str] = {}
    for line in comments:
        text = line.strip()
        if text.startswith("#"):
            text = text[1:].strip()
        if not text or text.startswith("-"):
            continue
        parts = text.split()
        if len(parts) < 2:
            continue
        raw[" ".join(parts[:-1])] = parts[-1]

    parsed: dict[str, object] = {}
    for key, value in raw.items():
        column = _KEY_MAP.get(key, _slug(key))
        parsed[column] = _cast(column, value)
    deliv = parsed.get("deliv_type")
    if isinstance(deliv, int):
        parsed["delivery_type"] = DELIVERY_TYPE_LABELS.get(deliv, "unknown")
    return parsed


def load_record(record_path: Path | str) -> CTGRecord:
    """Load one WFDB record's FHR and UC signals and its header metadata.

    Parameters
    ----------
    record_path:
        Path to the record with or without the ``.hea`` suffix.
    """
    path = Path(record_path)
    if path.suffix == ".hea":
        path = path.with_suffix("")
    record = wfdb.read_record(str(path), layout="uniform")
    names = [signal.name.upper() for signal in record.metadata.signals]
    if "FHR" not in names:
        raise ValueError(f"{path.name} has no FHR channel (found {names})")
    if "UC" not in names:
        raise ValueError(f"{path.name} has no UC channel (found {names})")
    metadata = parse_header_comments(list(record.metadata.comments or []))
    metadata["record_id"] = path.name
    metadata["fs"] = float(record.metadata.fs)
    metadata["n_samples"] = int(record.metadata.n_frames)
    if "ph" not in metadata:
        raise ValueError(f"{path.name} header has no pH field")
    values = np.asarray(record.signals.values, dtype=float)
    return CTGRecord(
        record_id=path.name,
        fs=float(record.metadata.fs),
        fhr=values[:, names.index("FHR")],
        uc=values[:, names.index("UC")],
        metadata=metadata,
    )


def build_records_table(raw_dir: Path | str) -> pd.DataFrame:
    """Build one row per record from the headers under ``raw_dir``.

    Outcome fields such as pH are stored here for labels and cohort tables.
    They are not features. See :func:`ctg.features.compute_features`.
    """
    root = Path(raw_dir)
    rows: list[dict[str, object]] = []
    for record_id in local_record_ids(root):
        loaded = load_record(root / record_id)
        row: dict[str, object] = {column: loaded.metadata.get(column) for column in TABLE_COLUMNS}
        row["record_id"] = loaded.record_id
        row["fs"] = loaded.fs
        row["n_samples"] = loaded.metadata["n_samples"]
        # header_json is the parsed metadata, not a second copy of itself.
        payload = {key: value for key, value in loaded.metadata.items() if key != "header_json"}
        row["header_json"] = json.dumps(payload, sort_keys=True, default=str)
        rows.append(row)
    frame = pd.DataFrame(rows, columns=TABLE_COLUMNS)
    if frame.empty:
        return frame
    return frame.sort_values("record_id").reset_index(drop=True)


def write_records_table(raw_dir: Path | str, out_path: Path | str) -> pd.DataFrame:
    """Write :func:`build_records_table` to a parquet file and return the frame."""
    frame = build_records_table(raw_dir)
    destination = Path(out_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    frame.to_parquet(destination, index=False)
    return frame


def main() -> None:
    """Write ``data/processed/records.parquet`` from the configured raw directory."""
    config = load_config()
    raw_dir = Path(config["data"]["raw_dir"])
    out_path = Path(config["data"]["records_parquet"])
    if not raw_dir.is_absolute():
        raw_dir = repo_root() / raw_dir
    if not out_path.is_absolute():
        out_path = repo_root() / out_path
    frame = write_records_table(raw_dir, out_path)
    missing_ph = int(frame["ph"].isna().sum()) if len(frame) else 0
    print(f"records={len(frame)} missing_ph={missing_ph} path={out_path}")


if __name__ == "__main__":
    main()
