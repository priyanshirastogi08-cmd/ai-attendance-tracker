from __future__ import annotations

from dataclasses import dataclass
import json
import math
from pathlib import Path
from typing import Any

import streamlit as st

DATA_FILE = Path(__file__).resolve().parent / "data" / "attendance.json"


class ValidationError(Exception):
    """Raised when attendance inputs or values are invalid."""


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
        if self.total_classes == 0 or self.target_pct >= 100.0:
            return 0
        if self.percentage < self.target_pct:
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

    def miss_attend_summary(self) -> str:
        if self.total_classes == 0:
            return "Log classes to see skip buffer & recovery target"
        if self.percentage >= self.target_pct:
            skippable = self.classes_can_miss()
            if skippable > 0:
                return f"Can miss {skippable} class(es) • Should attend: 0 more needed"
            return f"Can miss 0 class(es) • Should attend next class to stay safe"
        needed = self.classes_to_attend()
        return f"Can miss 0 class(es) • Should attend next {needed} class(es)"

    def to_dict(self) -> dict[str, Any]:
        return {
            "subject": self.subject,
            "attended": self.attended,
            "missed": self.missed,
            "target_pct": self.target_pct,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> SubjectRecord:
        return cls(
            subject=str(payload["subject"]),
            attended=int(payload.get("attended", 0)),
            missed=int(payload.get("missed", 0)),
            target_pct=float(payload.get("target_pct", 75.0)),
        )


@dataclass
class RiskReport:
    risk_score: float
    risk_tier: str
    headline: str
    anomaly_note: str | None


class AttendanceAIAdvisor:
    def score(self, record: SubjectRecord, avg_miss_rate: float) -> RiskReport:
        if record.total_classes == 0:
            return RiskReport(0.0, "Unscored", "No classes logged yet", None)

        deficit = max(0.0, record.target_pct - record.percentage)
        miss_ratio = record.missed / record.total_classes
        small_sample_boost = 8.0 if record.total_classes < 5 and record.percentage < record.target_pct else 0.0
        score = round(min(max(deficit * 2.2 + miss_ratio * 45.0 + small_sample_boost, 0.0), 100.0), 1)

        if record.percentage >= record.target_pct and score < 25.0:
            tier, headline = "Low", "Healthy standing"
        elif record.percentage >= record.target_pct - 5.0 and score < 60.0:
            tier, headline = "Medium", "Watch closely"
        else:
            tier, headline = "High", "Shortfall risk"

        anomaly = None
        if record.total_classes >= 4 and miss_ratio > avg_miss_rate + 0.15:
            anomaly = (
                f"Absence rate ({miss_ratio * 100:.1f}%) is well above your overall average "
                f"({avg_miss_rate * 100:.1f}%)."
            )
        elif record.total_classes < 3:
            anomaly = "Small class count — single sessions cause larger percentage swings."

        return RiskReport(score, tier, headline, anomaly)

    @staticmethod
    def simulate(record: SubjectRecord, fut_attended: int, fut_missed: int) -> tuple[float, int, int]:
        proj_att = record.attended + fut_attended
        proj_mis = record.missed + fut_missed
        proj_tot = proj_att + proj_mis
        pct = (proj_att / proj_tot) * 100.0 if proj_tot > 0 else 0.0
        temp = SubjectRecord(
            subject=record.subject,
            attended=proj_att,
            missed=proj_mis,
            target_pct=record.target_pct,
        )
        return pct, temp.classes_can_miss(), temp.classes_to_attend()


def load_data(path: Path) -> list[SubjectRecord]:
    if not path.exists():
        return []
    raw = path.read_text(encoding="utf-8").strip()
    if not raw:
        return []
    items = json.loads(raw)
    if not isinstance(items, list):
        return []
    return [SubjectRecord.from_dict(item) for item in items]


def save_data(path: Path, records: list[SubjectRecord]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps([r.to_dict() for r in records], indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def main() -> None:
    st.set_page_config(page_title="AI Attendance Tracker", page_icon="📊", layout="wide")

    if "records" not in st.session_state:
        st.session_state.records = load_data(DATA_FILE)

    records: list[SubjectRecord] = st.session_state.records
    advisor = AttendanceAIAdvisor()

    st.title("AI Attendance Tracker")
    st.caption("Track attendance, AI risk scores, safe classes you can miss, and classes you should attend.")

    # Sidebar: Add / Update Subject
    with st.sidebar:
        st.header("Add or Update Subject")
        with st.form("add_subject_form", clear_on_submit=True):
            subj_name = st.text_input("Subject Name", placeholder="e.g. Machine Learning")
            att_val = st.number_input("Classes Attended", min_value=0, step=1, value=0)
            mis_val = st.number_input("Classes Missed", min_value=0, step=1, value=0)
            tgt_val = st.number_input("Target Attendance (%)", min_value=1.0, max_value=100.0, step=1.0, value=75.0)
            submitted = st.form_submit_button("Save Subject", use_container_width=True)

        if submitted:
            try:
                new_rec = SubjectRecord(
                    subject=subj_name,
                    attended=int(att_val),
                    missed=int(mis_val),
                    target_pct=float(tgt_val),
                )
                existing_idx = next(
                    (i for i, r in enumerate(records) if r.subject.lower() == new_rec.subject.lower()),
                    None,
                )
                if existing_idx is not None:
                    records[existing_idx] = new_rec
                else:
                    records.append(new_rec)
                save_data(DATA_FILE, records)
                st.rerun()
            except ValidationError as exc:
                st.error(str(exc))

    if not records:
        st.info("No subjects added yet. Use the sidebar form to add your first subject.")
        return

    # Top Metrics
    total_att = sum(r.attended for r in records)
    total_mis = sum(r.missed for r in records)
    total_cls = total_att + total_mis
    overall_pct = (total_att / total_cls) * 100.0 if total_cls > 0 else 0.0
    avg_miss_rate = (total_mis / total_cls) if total_cls > 0 else 0.0
    total_can_miss = sum(r.classes_can_miss() for r in records)
    total_must_attend = sum(r.classes_to_attend() for r in records)

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Overall Attendance", f"{overall_pct:.2f}%", f"{total_att}/{total_cls} classes")
    m2.metric("Subjects Tracked", len(records))
    m3.metric("Total Classes You Can Miss", total_can_miss, "Across on-track subjects")
    m4.metric("Total Classes to Attend", total_must_attend, "To recover below-target subjects")

    # Overview Table
    st.subheader("Subject Overview & Skip / Recovery Targets")
    rows = []
    for r in records:
        rep = advisor.score(r, avg_miss_rate)
        rows.append(
            {
                "Subject": r.subject,
                "Attended": r.attended,
                "Missed": r.missed,
                "Total": r.total_classes,
                "Attendance %": f"{r.percentage:.2f}%",
                "Target %": f"{r.target_pct:.0f}%",
                "Status": r.status,
                "Can Miss": r.classes_can_miss(),
                "Should Attend": r.classes_to_attend(),
                "AI Risk": f"{rep.risk_tier} ({rep.risk_score:.0f}%)",
            }
        )
    st.dataframe(rows, use_container_width=True, hide_index=True)

    # Interactive Subject Controls + AI Advisor + What-If Simulator
    st.subheader("Quick Update, AI Advisor & What-If Simulator")
    names = [r.subject for r in records]
    selected_name = st.selectbox("Select Subject", names)
    idx = names.index(selected_name)
    rec = records[idx]
    report = advisor.score(rec, avg_miss_rate)

    c1, c2, c3, c4, c5 = st.columns(5)
    if c1.button("+1 Attended", use_container_width=True):
        rec.attended += 1
        save_data(DATA_FILE, records)
        st.rerun()
    if c2.button("-1 Attended", use_container_width=True):
        if rec.attended > 0:
            rec.attended -= 1
            save_data(DATA_FILE, records)
            st.rerun()
    if c3.button("+1 Missed", use_container_width=True):
        rec.missed += 1
        save_data(DATA_FILE, records)
        st.rerun()
    if c4.button("-1 Missed", use_container_width=True):
        if rec.missed > 0:
            rec.missed -= 1
            save_data(DATA_FILE, records)
            st.rerun()
    if c5.button("Delete Subject", use_container_width=True):
        records.pop(idx)
        save_data(DATA_FILE, records)
        st.rerun()

    s1, s2, s3 = st.columns(3)
    s1.metric("Current %", f"{rec.percentage:.2f}%", f"Target: {rec.target_pct:.0f}%")
    s2.metric("Classes You Can Miss", rec.classes_can_miss(), rec.status)
    s3.metric("Classes You Should Attend", rec.classes_to_attend(), report.headline)

    st.write(f"**Guidance:** {rec.miss_attend_summary()}")
    if report.anomaly_note:
        st.warning(f"**AI Note:** {report.anomaly_note}")

    st.markdown("#### What-If Simulation")
    w1, w2, w3 = st.columns([1, 1, 2])
    sim_att = w1.number_input("Upcoming Attended", min_value=0, step=1, value=2, key="sim_att")
    sim_mis = w2.number_input("Upcoming Missed", min_value=0, step=1, value=0, key="sim_mis")
    proj_pct, proj_miss_ok, proj_attend_req = advisor.simulate(rec, int(sim_att), int(sim_mis))
    with w3:
        st.markdown("<br>", unsafe_allow_html=True)
        st.success(
            f"Projected: **{proj_pct:.2f}%** • Can miss: **{proj_miss_ok}** • Should attend: **{proj_attend_req}**"
        )


if __name__ == "__main__":
    main()