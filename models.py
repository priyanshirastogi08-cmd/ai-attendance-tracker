from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any


class ValidationError(Exception):
    """Raised when attendance values or inputs are invalid."""


@dataclass
class SubjectRecord:
    subject: str
    attended: int = 0
    missed: int = 0
    target_pct: float = 75.0

    def __post_init__(self) -> None:
        cleaned = self.subject.strip()
        if not cleaned:
            raise ValidationError("Subject name cannot be empty.")
        if isinstance(self.attended, bool) or not isinstance(self.attended, int) or self.attended < 0:
            raise ValidationError("Attended classes must be a non-negative integer.")
        if isinstance(self.missed, bool) or not isinstance(self.missed, int) or self.missed < 0:
            raise ValidationError("Missed classes must be a non-negative integer.")

        target_val = float(self.target_pct)
        if math.isnan(target_val) or math.isinf(target_val) or not (1.0 <= target_val <= 100.0):
            raise ValidationError("Target percentage must be between 1 and 100.")

        self.subject = cleaned
        self.target_pct = target_val

    @property
    def total_classes(self) -> int:
        return self.attended + self.missed

    @property
    def percentage(self) -> float:
        if self.total_classes == 0:
            return 0.0
        return (self.attended / self.total_classes) * 100.0

    @property
    def status(self) -> str:
        if self.total_classes == 0:
            return "No Data"
        if self.percentage >= self.target_pct:
            return "On Track"
        if self.percentage >= self.target_pct - 5.0:
            return "Borderline"
        return "At Risk"

    def classes_can_miss(self) -> int:
        """Max consecutive classes that can be missed while staying >= target_pct."""
        if self.total_classes == 0 or self.target_pct >= 100.0 or self.percentage < self.target_pct:
            return 0
        t = max(self.target_pct, 1.0) / 100.0
        return max(0, math.floor(self.attended / t - self.total_classes + 1e-9))

    def classes_to_attend(self) -> int:
        """Min consecutive classes to attend to reach >= target_pct."""
        if self.total_classes == 0 or self.percentage >= self.target_pct:
            return 0
        if self.target_pct >= 100.0:
            return 999
        t = min(max(self.target_pct, 1.0), 99.9) / 100.0
        needed = (t * self.total_classes - self.attended) / (1.0 - t)
        return max(0, math.ceil(needed - 1e-9))

    def insight_text(self) -> str:
        if self.total_classes == 0:
            return "No classes logged yet — add attended and missed counts to see skip & recovery numbers."
        can_miss = self.classes_can_miss()
        must_attend = self.classes_to_attend()
        if self.percentage >= self.target_pct:
            if can_miss > 0:
                return f"Can miss {can_miss} class(es) • Should attend 0 more to meet {self.target_pct:.0f}%."
            return f"Can miss 0 class(es) • Should attend next class to stay at/above {self.target_pct:.0f}%."
        return f"Can miss 0 class(es) • Should attend next {must_attend} class(es) to reach {self.target_pct:.0f}%."

    def to_dict(self) -> dict[str, Any]:
        return {
            "subject": self.subject,
            "attended": self.attended,
            "missed": self.missed,
            "target_pct": self.target_pct,
        }

    @classmethod
    def from_dict(cls, payload: Any) -> SubjectRecord:
        if not isinstance(payload, dict):
            raise ValidationError("Each attendance record must be a JSON object.")
        if "subject" not in payload:
            raise ValidationError("Missing 'subject' field.")

        attended = payload.get("attended", 0)
        missed = payload.get("missed", 0)
        target_pct = payload.get("target_pct", 75.0)

        if isinstance(attended, bool) or not isinstance(attended, int):
            raise ValidationError("Invalid 'attended' value.")
        if isinstance(missed, bool) or not isinstance(missed, int):
            raise ValidationError("Invalid 'missed' value.")
        if isinstance(target_pct, bool) or not isinstance(target_pct, (int, float)):
            raise ValidationError("Invalid 'target_pct' value.")

        return cls(
            subject=str(payload["subject"]),
            attended=attended,
            missed=missed,
            target_pct=float(target_pct),
        )


class AttendanceEngine:
    def __init__(self, records: list[SubjectRecord] | None = None) -> None:
        self.records: list[SubjectRecord] = list(records) if records else []

    def get_record(self, index: int) -> SubjectRecord:
        if index < 0 or index >= len(self.records):
            raise ValidationError("Invalid subject selection.")
        return self.records[index]

    def add_subject(
        self,
        name: str,
        attended: int = 0,
        missed: int = 0,
        target_pct: float = 75.0,
    ) -> SubjectRecord:
        normalized = name.strip()
        if not normalized:
            raise ValidationError("Subject name cannot be empty.")

        for existing in self.records:
            if existing.subject.lower() == normalized.lower():
                raise ValidationError(f"Subject '{existing.subject}' already exists.")

        record = SubjectRecord(
            subject=normalized,
            attended=attended,
            missed=missed,
            target_pct=target_pct,
        )
        self.records.append(record)
        return record

    def adjust_counts(self, index: int, attended_delta: int = 0, missed_delta: int = 0) -> SubjectRecord:
        rec = self.get_record(index)
        next_attended = rec.attended + attended_delta
        next_missed = rec.missed + missed_delta

        if next_attended < 0:
            raise ValidationError("Attended classes cannot go below 0.")
        if next_missed < 0:
            raise ValidationError("Missed classes cannot go below 0.")

        rec.attended = next_attended
        rec.missed = next_missed
        return rec

    def set_target(self, index: int, target_pct: float) -> SubjectRecord:
        rec = self.get_record(index)
        if math.isnan(target_pct) or math.isinf(target_pct) or not (1.0 <= target_pct <= 100.0):
            raise ValidationError("Target percentage must be between 1 and 100.")
        rec.target_pct = float(target_pct)
        return rec

    def remove_subject(self, index: int) -> SubjectRecord:
        self.get_record(index)
        return self.records.pop(index)

    def total_can_miss(self) -> int:
        return sum(r.classes_can_miss() for r in self.records)

    def total_should_attend(self) -> int:
        return sum(r.classes_to_attend() for r in self.records)

    def overall_metrics(self) -> dict[str, Any]:
        subjects_count = len(self.records)
        attended = sum(r.attended for r in self.records)
        missed = sum(r.missed for r in self.records)
        total = attended + missed
        percentage = (attended / total) * 100.0 if total > 0 else 0.0
        avg_target = (
            sum(r.target_pct for r in self.records) / subjects_count
            if subjects_count > 0
            else 75.0
        )
        return {
            "subjects_count": subjects_count,
            "attended": attended,
            "missed": missed,
            "total": total,
            "percentage": percentage,
            "avg_target": avg_target,
            "can_miss": self.total_can_miss(),
            "should_attend": self.total_should_attend(),
        }