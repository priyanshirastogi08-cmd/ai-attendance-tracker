from __future__ import annotations

from dataclasses import dataclass

from models import AttendanceEngine, SubjectRecord, ValidationError


@dataclass
class SubjectRiskReport:
    risk_score: float
    risk_tier: str
    headline: str
    recommendation: str
    can_miss: int
    should_attend: int
    anomaly_note: str | None = None


class AttendanceAIAdvisor:
    """Heuristic risk scorer, anomaly detector, and what-if planner."""

    def score_subject(self, record: SubjectRecord, avg_miss_rate: float = 0.0) -> SubjectRiskReport:
        can_miss = record.classes_can_miss()
        should_attend = record.classes_to_attend()

        if record.total_classes == 0:
            return SubjectRiskReport(
                risk_score=0.0,
                risk_tier="Unscored",
                headline="No classes logged yet",
                recommendation=record.insight_text(),
                can_miss=0,
                should_attend=0,
                anomaly_note=None,
            )

        deficit = max(0.0, record.target_pct - record.percentage)
        miss_ratio = record.missed / record.total_classes
        sample_penalty = 8.0 if record.total_classes < 5 and record.percentage < record.target_pct else 0.0
        raw_score = deficit * 2.2 + miss_ratio * 45.0 + sample_penalty
        risk_score = round(min(max(raw_score, 0.0), 100.0), 1)

        if record.percentage >= record.target_pct and risk_score < 25.0:
            risk_tier = "Low"
            headline = "Healthy attendance standing"
        elif record.percentage >= record.target_pct - 5.0 and risk_score < 60.0:
            risk_tier = "Medium"
            headline = "Watch attendance closely"
        else:
            risk_tier = "High"
            headline = "Attendance shortfall risk"

        anomaly_note: str | None = None
        if record.total_classes >= 4 and miss_ratio > avg_miss_rate + 0.15:
            anomaly_note = (
                f"Anomaly: Absence rate ({miss_ratio * 100:.1f}%) is notably higher than "
                f"your overall average ({avg_miss_rate * 100:.1f}%)."
            )
        elif record.total_classes < 3:
            anomaly_note = "Early sample: Small total class count; single sessions cause larger % swings."

        return SubjectRiskReport(
            risk_score=risk_score,
            risk_tier=risk_tier,
            headline=headline,
            recommendation=record.insight_text(),
            can_miss=can_miss,
            should_attend=should_attend,
            anomaly_note=anomaly_note,
        )

    def simulate_future(
        self,
        record: SubjectRecord,
        future_attended: int,
        future_missed: int,
    ) -> tuple[float, str, int, int]:
        if isinstance(future_attended, bool) or not isinstance(future_attended, int) or future_attended < 0:
            raise ValidationError("Future attended classes must be a non-negative integer.")
        if isinstance(future_missed, bool) or not isinstance(future_missed, int) or future_missed < 0:
            raise ValidationError("Future missed classes must be a non-negative integer.")

        proj_attended = record.attended + future_attended
        proj_missed = record.missed + future_missed
        proj_total = proj_attended + proj_missed

        if proj_total == 0:
            raise ValidationError("Projected total classes cannot be zero.")

        sim_pct = (proj_attended / proj_total) * 100.0
        projected_record = SubjectRecord(
            subject=record.subject,
            attended=proj_attended,
            missed=proj_missed,
            target_pct=record.target_pct,
        )
        verdict = "On Track" if sim_pct >= record.target_pct else "Below Target"
        return sim_pct, verdict, projected_record.classes_can_miss(), projected_record.classes_to_attend()

    def portfolio_summary(self, engine: AttendanceEngine) -> str:
        if not engine.records:
            return "AI Advisor: No subjects added yet."

        metrics = engine.overall_metrics()
        avg_miss = (metrics["missed"] / metrics["total"]) if metrics["total"] > 0 else 0.0

        at_risk = [
            r.subject
            for r in engine.records
            if self.score_subject(r, avg_miss).risk_tier == "High"
        ]
        skip_info = f"Can miss {metrics['can_miss']} • Should attend {metrics['should_attend']}"

        if not at_risk:
            return (
                f"AI Advisor: All {len(engine.records)} subject(s) in healthy/moderate standing "
                f"({metrics['percentage']:.2f}%) | {skip_info}."
            )

        preview = ", ".join(at_risk[:3])
        extra = f" (+{len(at_risk) - 3} more)" if len(at_risk) > 3 else ""
        return f"AI Advisor: Focus on {preview}{extra} | {skip_info}."