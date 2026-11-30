# AI Attendance Tracker
**[Live Web Demo](https://ai-attendance-tracker-9j2ou68hk8yc822n5dcyzq.streamlit.app/)**

A dual-platform attendance analytics application featuring an interactive **Streamlit web interface** and a standalone **Tkinter desktop GUI**. Built on a shared core engine, the application monitors subject-level attendance, computes exact skip buffers and recovery thresholds, evaluates risk tiers, and runs what-if attendance projections.

---

## Key Capabilities

- **Skip Buffer & Recovery Analytics:** Computes the exact number of classes you **can miss** while staying above your target percentage and the exact number of consecutive classes you **should attend** to recover from a deficit.
- **Heuristic Risk Scoring & Anomaly Detection:** Assigns a 0–100 risk score (`Low`, `Medium`, `High`) to every subject and flags subjects whose absence rate deviates significantly from your portfolio average.
- **What-If Scenario Simulator:** Models future attended and missed sessions to preview projected attendance percentages and updated skip/recovery counts before committing to absences.
- **Real-Time Visual Progress:** Displays progress bars comparing individual subjects and overall attendance against configurable target thresholds.
- **Local Persistence & Reporting:** Automatically persists records in JSON format and generates downloadable CSV attendance reports.

---

## Architecture & Project Structure

Both frontends share the same data models, advisor engine, and storage layer:

```text
ai-attendance-tracker/
├── app.py              # Streamlit web application frontend
├── main.py             # Desktop GUI entry point and data-path resolver
├── ui.py               # Tkinter desktop interface and canvas visualizations
├── models.py           # Core SubjectRecord and AttendanceEngine domain logic
├── ai_advisor.py       # Risk scoring, anomaly detection, and simulation engine
├── storage.py          # Atomic JSON persistence and CSV report exporter
├── build.py            # PyInstaller packaging script for standalone binaries
├── pyproject.toml      # Project metadata and configuration
├── requirements.txt    # Python package dependencies
└── README.md           # Project documentation
```

## Author

**Priyanshi Rastogi**  
B.Tech in Computer Science and Engineering, IIIT Pune  
- GitHub: [@priyanshirastogi08-cmd](https://github.com/priyanshirastogi08-cmd)
