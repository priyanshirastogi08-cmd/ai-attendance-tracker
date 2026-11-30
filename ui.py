from __future__ import annotations

import logging
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from ai_advisor import AttendanceAIAdvisor
from models import AttendanceEngine, SubjectRecord, ValidationError
from storage import StorageError, export_csv_report, load_records, save_records

logger = logging.getLogger(__name__)


class AttendanceTrackerWindow(tk.Tk):
    def __init__(self, data_file: Path) -> None:
        super().__init__()
        self.data_file = data_file
        self.advisor = AttendanceAIAdvisor()

        self.title("AI Attendance Tracker")
        self.geometry("1180x780")
        self.minsize(980, 660)

        self._configure_styles()

        try:
            loaded = load_records(self.data_file)
        except StorageError as exc:
            logger.warning("Failed initial load: %s", exc)
            messagebox.showwarning("Data Notice", f"{exc}\nStarting with an empty list.")
            loaded = []

        self.engine = AttendanceEngine(loaded)
        self._visible_indices: list[int] = []

        self._build_ui()
        self._refresh_view()

    def _configure_styles(self) -> None:
        style = ttk.Style(self)
        if "clam" in style.theme_names():
            style.theme_use("clam")

        style.configure("TFrame", background="#f4f6f9")
        style.configure("TLabelframe", background="#ffffff", relief="solid", borderwidth=1)
        style.configure(
            "TLabelframe.Label",
            background="#ffffff",
            foreground="#0f172a",
            font=("Segoe UI", 10, "bold"),
        )
        style.configure("TLabel", background="#ffffff", foreground="#1e293b", font=("Segoe UI", 9))
        style.configure("Header.TLabel", background="#f4f6f9", foreground="#0f172a", font=("Segoe UI", 15, "bold"))
        style.configure("SubHeader.TLabel", background="#f4f6f9", foreground="#475569", font=("Segoe UI", 9))
        style.configure("Badge.TLabel", background="#e0e7ff", foreground="#1e3a8a", font=("Segoe UI", 9, "bold"), padding=(8, 3))
        style.configure("TButton", font=("Segoe UI", 9), padding=(10, 5))
        style.configure("Accent.TButton", font=("Segoe UI", 9, "bold"), padding=(12, 5))
        style.configure("Treeview", font=("Segoe UI", 9), rowheight=28)
        style.configure("Treeview.Heading", font=("Segoe UI", 9, "bold"))

    def _build_ui(self) -> None:
        self.configure(bg="#f4f6f9")

        # Top Header
        top_bar = ttk.Frame(self)
        top_bar.pack(fill="x", padx=16, pady=(14, 6))

        left_header = ttk.Frame(top_bar)
        left_header.pack(side="left", fill="x", expand=True)

        title_row = ttk.Frame(left_header)
        title_row.pack(anchor="w")
        ttk.Label(title_row, text="AI Attendance Tracker", style="Header.TLabel").pack(side="left")
        ttk.Label(title_row, text="AI Advisor", style="Badge.TLabel").pack(side="left", padx=(10, 0))

        ttk.Label(
            left_header,
            text="Track attendance, safe classes you can miss, classes to attend, AI risk & what-if simulations",
            style="SubHeader.TLabel",
        ).pack(anchor="w", pady=(2, 0))

        ttk.Button(top_bar, text="Export CSV Report", command=self._on_export_csv).pack(side="right", padx=(6, 0))

        # Add Subject Card
        add_card = ttk.LabelFrame(self, text="Add / Update Subject", padding=10)
        add_card.pack(fill="x", padx=16, pady=4)

        ttk.Label(add_card, text="Subject").grid(row=0, column=0, padx=(0, 6))
        self.subject_var = tk.StringVar()
        ttk.Entry(add_card, textvariable=self.subject_var, width=28).grid(row=0, column=1, padx=(0, 12))

        ttk.Label(add_card, text="Attended").grid(row=0, column=2, padx=(0, 6))
        self.attended_var = tk.StringVar(value="0")
        ttk.Entry(add_card, textvariable=self.attended_var, width=7).grid(row=0, column=3, padx=(0, 12))

        ttk.Label(add_card, text="Missed").grid(row=0, column=4, padx=(0, 6))
        self.missed_var = tk.StringVar(value="0")
        ttk.Entry(add_card, textvariable=self.missed_var, width=7).grid(row=0, column=5, padx=(0, 12))

        ttk.Label(add_card, text="Target %").grid(row=0, column=6, padx=(0, 6))
        self.target_var = tk.StringVar(value="75")
        ttk.Entry(add_card, textvariable=self.target_var, width=7).grid(row=0, column=7, padx=(0, 12))

        ttk.Button(add_card, text="+ Add Subject", style="Accent.TButton", command=self._on_add_subject).grid(
            row=0, column=8
        )

        # Search & Filter Bar
        filter_bar = ttk.Frame(self)
        filter_bar.pack(fill="x", padx=16, pady=(6, 2))

        ttk.Label(filter_bar, text="Search Subject:", background="#f4f6f9").pack(side="left", padx=(0, 6))
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *_: self._refresh_view())
        ttk.Entry(filter_bar, textvariable=self.search_var, width=22).pack(side="left", padx=(0, 14))

        ttk.Label(filter_bar, text="Status:", background="#f4f6f9").pack(side="left", padx=(0, 6))
        self.filter_var = tk.StringVar(value="All")
        filter_combo = ttk.Combobox(
            filter_bar,
            textvariable=self.filter_var,
            values=["All", "On Track", "Borderline", "At Risk"],
            state="readonly",
            width=14,
        )
        filter_combo.pack(side="left")
        filter_combo.bind("<<ComboboxSelected>>", lambda *_: self._refresh_view())

        # Split Middle Area: Left = Table, Right = Visual Chart
        middle_pane = ttk.Frame(self)
        middle_pane.pack(fill="both", expand=True, padx=16, pady=6)

        table_card = ttk.LabelFrame(middle_pane, text="Subject Attendance, Skip Buffer & Recovery Plan", padding=8)
        table_card.pack(side="left", fill="both", expand=True, padx=(0, 8))

        columns = (
            "subject",
            "attended",
            "missed",
            "total",
            "percentage",
            "target",
            "can_miss",
            "should_attend",
            "status",
            "ai_risk",
        )
        self.tree = ttk.Treeview(table_card, columns=columns, show="headings", selectmode="browse")

        col_specs = {
            "subject": ("Subject", 155, "w"),
            "attended": ("Attended", 68, "center"),
            "missed": ("Missed", 62, "center"),
            "total": ("Total", 56, "center"),
            "percentage": ("Attendance %", 92, "center"),
            "target": ("Target", 60, "center"),
            "can_miss": ("Can Miss", 76, "center"),
            "should_attend": ("Should Attend", 96, "center"),
            "status": ("Status", 88, "center"),
            "ai_risk": ("AI Risk", 115, "center"),
        }
        for col, (title, width, anchor) in col_specs.items():
            self.tree.heading(col, text=title)
            self.tree.column(col, width=width, anchor=anchor)

        self.tree.tag_configure("on_track", background="#ecfdf5", foreground="#065f46")
        self.tree.tag_configure("borderline", background="#fffbeb", foreground="#92400e")
        self.tree.tag_configure("at_risk", background="#fef2f2", foreground="#991b1b")
        self.tree.tag_configure("no_data", background="#f8fafc", foreground="#475569")

        self.tree.bind("<<TreeviewSelect>>", lambda *_: self._on_row_selected())

        y_scroll = ttk.Scrollbar(table_card, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=y_scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        y_scroll.pack(side="right", fill="y")

        # Visual Analytics Card
        chart_card = ttk.LabelFrame(middle_pane, text="Visual Attendance Analytics", padding=10)
        chart_card.pack(side="right", fill="y")

        self.chart_canvas = tk.Canvas(
            chart_card,
            width=300,
            height=275,
            bg="#ffffff",
            highlightthickness=0,
        )
        self.chart_canvas.pack(fill="both", expand=True)
        self.chart_canvas.bind("<Configure>", lambda *_: self._draw_visuals())

        # Class Controls + AI Advisor & What-If Simulator Card
        ai_card = ttk.LabelFrame(self, text="Class Controls, Skip / Attend Planner & What-If Simulator", padding=10)
        ai_card.pack(fill="x", padx=16, pady=(4, 8))

        btn_row = ttk.Frame(ai_card)
        btn_row.pack(fill="x")

        ttk.Button(btn_row, text="Attended +1", command=lambda: self._adjust(1, 0)).pack(side="left", padx=(0, 6))
        ttk.Button(btn_row, text="Attended -1", command=lambda: self._adjust(-1, 0)).pack(side="left", padx=(0, 16))
        ttk.Button(btn_row, text="Missed +1", command=lambda: self._adjust(0, 1)).pack(side="left", padx=(0, 6))
        ttk.Button(btn_row, text="Missed -1", command=lambda: self._adjust(0, -1)).pack(side="left", padx=(0, 16))

        ttk.Label(btn_row, text="Target %:").pack(side="left", padx=(0, 4))
        self.new_target_var = tk.StringVar(value="75")
        ttk.Entry(btn_row, textvariable=self.new_target_var, width=6).pack(side="left", padx=(0, 6))
        ttk.Button(btn_row, text="Set Target", command=self._on_apply_target).pack(side="left", padx=(0, 8))

        ttk.Button(btn_row, text="Delete", command=self._on_delete).pack(side="right")

        self.ai_headline_var = tk.StringVar(value="Select a subject to see classes you can miss and classes to attend.")
        ttk.Label(ai_card, textvariable=self.ai_headline_var, font=("Segoe UI", 9, "bold")).pack(
            anchor="w", pady=(8, 2)
        )

        self.ai_detail_var = tk.StringVar(value="")
        ttk.Label(ai_card, textvariable=self.ai_detail_var).pack(anchor="w")

        self.ai_anomaly_var = tk.StringVar(value="")
        ttk.Label(ai_card, textvariable=self.ai_anomaly_var, foreground="#b45309", font=("Segoe UI", 9, "italic")).pack(
            anchor="w", pady=(2, 6)
        )

        sim_row = ttk.Frame(ai_card)
        sim_row.pack(fill="x", pady=(2, 0))

        ttk.Label(sim_row, text="What-If Simulation  |  Future Attended:").pack(side="left", padx=(0, 4))
        self.sim_att_var = tk.StringVar(value="2")
        ttk.Entry(sim_row, textvariable=self.sim_att_var, width=5).pack(side="left", padx=(0, 10))

        ttk.Label(sim_row, text="Future Missed:").pack(side="left", padx=(0, 4))
        self.sim_mis_var = tk.StringVar(value="0")
        ttk.Entry(sim_row, textvariable=self.sim_mis_var, width=5).pack(side="left", padx=(0, 10))

        ttk.Button(sim_row, text="Simulate", command=self._on_simulate).pack(side="left", padx=(0, 12))

        self.sim_result_var = tk.StringVar(value="")
        ttk.Label(sim_row, textvariable=self.sim_result_var, font=("Segoe UI", 9, "bold")).pack(side="left")

        # Footer Summary
        footer = ttk.Frame(self)
        footer.pack(fill="x", padx=16, pady=(0, 12))

        self.summary_var = tk.StringVar()
        ttk.Label(footer, textvariable=self.summary_var, style="SubHeader.TLabel").pack(anchor="w")

        self.portfolio_ai_var = tk.StringVar()
        ttk.Label(footer, textvariable=self.portfolio_ai_var, style="SubHeader.TLabel").pack(anchor="w")

    def _avg_miss_rate(self) -> float:
        metrics = self.engine.overall_metrics()
        return (metrics["missed"] / metrics["total"]) if metrics["total"] > 0 else 0.0

    def _selected_engine_index(self) -> int:
        selected = self.tree.selection()
        if not selected:
            raise ValidationError("Select a subject row first.")
        pos = int(selected[0])
        if pos < 0 or pos >= len(self._visible_indices):
            raise ValidationError("Selected row is out of range.")
        return self._visible_indices[pos]

    def _on_row_selected(self) -> None:
        self._update_ai_panel()
        self._draw_visuals()

    def _on_add_subject(self) -> None:
        try:
            attended = int(self.attended_var.get().strip())
            missed = int(self.missed_var.get().strip())
            target_pct = float(self.target_var.get().strip())

            record = self.engine.add_subject(
                name=self.subject_var.get(),
                attended=attended,
                missed=missed,
                target_pct=target_pct,
            )
            save_records(self.data_file, self.engine.records)

            self.subject_var.set("")
            self.attended_var.set("0")
            self.missed_var.set("0")
            self._refresh_view(select_record=record)
        except ValueError:
            messagebox.showerror("Invalid Input", "Attended and Missed must be integers; Target must be numeric.")
        except (ValidationError, StorageError) as exc:
            messagebox.showerror("Error", str(exc))

    def _adjust(self, attended_delta: int, missed_delta: int) -> None:
        try:
            idx = self._selected_engine_index()
            record = self.engine.adjust_counts(idx, attended_delta=attended_delta, missed_delta=missed_delta)
            save_records(self.data_file, self.engine.records)
            self._refresh_view(select_record=record)
        except (ValidationError, StorageError) as exc:
            messagebox.showwarning("Update Blocked", str(exc))

    def _on_apply_target(self) -> None:
        try:
            idx = self._selected_engine_index()
            target = float(self.new_target_var.get().strip())
            record = self.engine.set_target(idx, target)
            save_records(self.data_file, self.engine.records)
            self._refresh_view(select_record=record)
        except ValueError:
            messagebox.showerror("Invalid Target", "Target percentage must be a number between 1 and 100.")
        except (ValidationError, StorageError) as exc:
            messagebox.showwarning("Target Update Failed", str(exc))

    def _on_delete(self) -> None:
        try:
            idx = self._selected_engine_index()
            record = self.engine.get_record(idx)
            if not messagebox.askyesno("Confirm Delete", f"Delete '{record.subject}'?"):
                return
            self.engine.remove_subject(idx)
            save_records(self.data_file, self.engine.records)
            self._refresh_view()
        except (ValidationError, StorageError) as exc:
            messagebox.showwarning("Delete Failed", str(exc))

    def _on_simulate(self) -> None:
        try:
            idx = self._selected_engine_index()
            record = self.engine.get_record(idx)
            fut_att = int(self.sim_att_var.get().strip())
            fut_mis = int(self.sim_mis_var.get().strip())

            sim_pct, verdict, proj_miss_ok, proj_attend_req = self.advisor.simulate_future(
                record, fut_att, fut_mis
            )
            self.sim_result_var.set(
                f"→ Projected: {sim_pct:.2f}% ({verdict}) | Can miss: {proj_miss_ok} | Should attend: {proj_attend_req}"
            )
        except ValueError:
            messagebox.showerror("Invalid Simulation Input", "Future Attended and Missed must be whole numbers.")
        except ValidationError as exc:
            messagebox.showwarning("Simulation Info", str(exc))

    def _on_export_csv(self) -> None:
        if not self.engine.records:
            messagebox.showinfo("Nothing to Export", "Add subjects first before exporting CSV.")
            return

        chosen = filedialog.asksaveasfilename(
            title="Export Attendance Report",
            defaultextension=".csv",
            initialfile="Attendance_Report.csv",
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
        )
        if not chosen:
            return

        try:
            export_csv_report(Path(chosen), self.engine.records)
            messagebox.showinfo("Exported", f"Attendance report saved to:\n{chosen}")
        except StorageError as exc:
            messagebox.showerror("Export Failed", str(exc))

    @staticmethod
    def _row_tag(status: str) -> str:
        return {
            "On Track": "on_track",
            "Borderline": "borderline",
            "At Risk": "at_risk",
            "No Data": "no_data",
        }.get(status, "no_data")

    @staticmethod
    def _status_fill(status: str) -> str:
        return {
            "On Track": "#10b981",
            "Borderline": "#f59e0b",
            "At Risk": "#ef4444",
            "No Data": "#94a3b8",
        }.get(status, "#94a3b8")

    def _draw_visuals(self) -> None:
        c = self.chart_canvas
        c.delete("all")

        w = max(c.winfo_width(), 280)
        pad = 12
        bar_w = w - 2 * pad

        metrics = self.engine.overall_metrics()
        overall_pct = metrics["percentage"]
        avg_target = metrics["avg_target"]

        c.create_text(
            pad,
            12,
            anchor="w",
            text=f"Overall Progress: {overall_pct:.1f}%",
            font=("Segoe UI", 9, "bold"),
            fill="#0f172a",
        )

        y0, y1 = 26, 44
        c.create_rectangle(pad, y0, pad + bar_w, y1, fill="#e2e8f0", outline="")

        fill_color = (
            "#10b981"
            if overall_pct >= avg_target
            else ("#f59e0b" if overall_pct >= avg_target - 5 else "#ef4444")
        )
        filled_w = (min(max(overall_pct, 0.0), 100.0) / 100.0) * bar_w
        if filled_w > 0:
            c.create_rectangle(pad, y0, pad + filled_w, y1, fill=fill_color, outline="")

        target_x = pad + (min(max(avg_target, 0.0), 100.0) / 100.0) * bar_w
        c.create_line(target_x, y0 - 3, target_x, y1 + 3, fill="#0f172a", width=2)
        c.create_text(
            pad + bar_w,
            12,
            anchor="e",
            text=f"Target ~{avg_target:.0f}%",
            font=("Segoe UI", 8),
            fill="#475569",
        )

        c.create_line(pad, 58, pad + bar_w, 58, fill="#e2e8f0")

        c.create_text(
            pad,
            72,
            anchor="w",
            text="Subject Attendance Comparison",
            font=("Segoe UI", 9, "bold"),
            fill="#0f172a",
        )

        if not self.engine.records:
            c.create_text(
                w / 2,
                165,
                text="Add subjects to see\nlive attendance bars",
                justify="center",
                font=("Segoe UI", 9),
                fill="#64748b",
            )
            return

        selected_idx: int | None = None
        try:
            selected_idx = self._selected_engine_index()
        except ValidationError:
            selected_idx = None

        top_y = 92
        row_step = 34
        max_rows = 5

        for i, rec in enumerate(self.engine.records[:max_rows]):
            ry = top_y + i * row_step
            label = rec.subject if len(rec.subject) <= 18 else rec.subject[:16] + ".."
            is_selected = selected_idx == i

            c.create_text(
                pad,
                ry,
                anchor="w",
                text=label,
                font=("Segoe UI", 8, "bold" if is_selected else "normal"),
                fill="#0f172a",
            )
            c.create_text(
                pad + bar_w,
                ry,
                anchor="e",
                text=f"{rec.percentage:.1f}%",
                font=("Segoe UI", 8, "bold"),
                fill="#334155",
            )

            by0, by1 = ry + 9, ry + 20
            c.create_rectangle(pad, by0, pad + bar_w, by1, fill="#f1f5f9", outline="#cbd5e1" if is_selected else "")

            sub_fill = (min(max(rec.percentage, 0.0), 100.0) / 100.0) * bar_w
            if sub_fill > 0:
                c.create_rectangle(pad, by0, pad + sub_fill, by1, fill=self._status_fill(rec.status), outline="")

            sub_target_x = pad + (min(max(rec.target_pct, 0.0), 100.0) / 100.0) * bar_w
            c.create_line(sub_target_x, by0 - 2, sub_target_x, by1 + 2, fill="#1e293b", width=1.5)

        if len(self.engine.records) > max_rows:
            extra = len(self.engine.records) - max_rows
            c.create_text(
                pad,
                top_y + max_rows * row_step + 4,
                anchor="w",
                text=f"+ {extra} more subject(s) in table",
                font=("Segoe UI", 8, "italic"),
                fill="#64748b",
            )

    def _refresh_view(self, select_record: SubjectRecord | None = None) -> None:
        query = self.search_var.get().strip().lower()
        status_filter = self.filter_var.get()
        avg_miss = self._avg_miss_rate()

        for row_id in self.tree.get_children():
            self.tree.delete(row_id)
        self._visible_indices.clear()

        target_iid: str | None = None

        for idx, rec in enumerate(self.engine.records):
            if query and query not in rec.subject.lower():
                continue
            if status_filter != "All" and rec.status != status_filter:
                continue

            report = self.advisor.score_subject(rec, avg_miss)
            iid = str(len(self._visible_indices))
            self._visible_indices.append(idx)

            self.tree.insert(
                "",
                "end",
                iid=iid,
                values=(
                    rec.subject,
                    rec.attended,
                    rec.missed,
                    rec.total_classes,
                    f"{rec.percentage:.2f}%",
                    f"{rec.target_pct:.0f}%",
                    report.can_miss,
                    report.should_attend,
                    rec.status,
                    f"{report.risk_tier} ({report.risk_score:.0f}%)",
                ),
                tags=(self._row_tag(rec.status),),
            )

            if select_record is not None and rec is select_record:
                target_iid = iid

        if target_iid is not None:
            self.tree.selection_set(target_iid)
            self.tree.focus(target_iid)

        self._update_ai_panel()
        self._update_footer()
        self._draw_visuals()

    def _update_ai_panel(self) -> None:
        try:
            idx = self._selected_engine_index()
            rec = self.engine.get_record(idx)
            report = self.advisor.score_subject(rec, self._avg_miss_rate())
            self.ai_headline_var.set(
                f"{rec.subject} — {report.headline}  |  Can Miss: {report.can_miss}  |  "
                f"Should Attend: {report.should_attend}  |  AI Risk: {report.risk_score:.0f}%"
            )
            self.ai_detail_var.set(report.recommendation)
            self.ai_anomaly_var.set(report.anomaly_note or "")
            self.sim_result_var.set("")
        except ValidationError:
            self.ai_headline_var.set("Select a subject row to see classes you can miss and classes to attend.")
            self.ai_detail_var.set("")
            self.ai_anomaly_var.set("")
            self.sim_result_var.set("")

    def _update_footer(self) -> None:
        metrics = self.engine.overall_metrics()
        self.summary_var.set(
            f"Subjects: {metrics['subjects_count']}  |  Attended: {metrics['attended']}  |  "
            f"Missed: {metrics['missed']}  |  Total: {metrics['total']}  |  "
            f"Overall: {metrics['percentage']:.2f}%  |  Can Miss: {metrics['can_miss']}  |  "
            f"Should Attend: {metrics['should_attend']}"
        )
        self.portfolio_ai_var.set(self.advisor.portfolio_summary(self.engine))