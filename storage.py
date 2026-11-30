from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from models import SubjectRecord, ValidationError


class StorageError(Exception):
    """Raised when reading, writing, or exporting attendance files fails."""


def load_records(file_path: Path) -> list[SubjectRecord]:
    if not file_path.exists():
        return []

    try:
        raw = file_path.read_text(encoding="utf-8").strip()
        if not raw:
            return []
        data: Any = json.loads(raw)
        if not isinstance(data, list):
            raise StorageError("Attendance JSON root must be a list.")
        return [SubjectRecord.from_dict(item) for item in data]
    except (OSError, json.JSONDecodeError, ValueError, TypeError, ValidationError) as exc:
        raise StorageError(f"Could not load '{file_path.name}': {exc}") from exc


def save_records(file_path: Path, records: list[SubjectRecord]) -> None:
    try:
        file_path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = file_path.with_suffix(f"{file_path.suffix}.tmp")
        payload = json.dumps([r.to_dict() for r in records], indent=2) + "\n"
        temp_path.write_text(payload, encoding="utf-8")
        temp_path.replace(file_path)
    except OSError as exc:
        raise StorageError(f"Could not save '{file_path.name}': {exc}") from exc


def export_csv_report(csv_path: Path, records: list[SubjectRecord]) -> None:
    try:
        csv_path.parent.mkdir(parents=True, exist_ok=True)
        fieldnames = [
            "Subject",
            "Attended",
            "Missed",
            "Total Classes",
            "Attendance (%)",
            "Target (%)",
            "Status",
            "Recommendation",
        ]
        with csv_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for r in records:
                writer.writerow(
                    {
                        "Subject": r.subject,
                        "Attended": r.attended,
                        "Missed": r.missed,
                        "Total Classes": r.total_classes,
                        "Attendance (%)": f"{r.percentage:.2f}",
                        "Target (%)": f"{r.target_pct:.2f}",
                        "Status": r.status,
                        "Recommendation": r.insight_text(),
                    }
                )
    except OSError as exc:
        raise StorageError(f"Failed to export CSV: {exc}") from exc