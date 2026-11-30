from __future__ import annotations

import logging
import os
from pathlib import Path
import sys

from ui import AttendanceTrackerWindow


def _get_app_data_dir() -> Path:
    """
    Returns a writable directory for user data & logs.
    - When running from source, uses ./data next to the project.
    - When frozen (e.g. PyInstaller .exe), uses OS user data folder so Program Files isn't written to.
    """
    if getattr(sys, "frozen", False):
        if sys.platform == "win32":
            base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
            return base / "AttendanceTrackerAI"
        if sys.platform == "darwin":
            return Path.home() / "Library" / "Application Support" / "AttendanceTrackerAI"
        return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "AttendanceTrackerAI"

    return Path(__file__).resolve().parent / "data"


def configure_logging(log_file: Path) -> None:
    log_file.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[logging.FileHandler(log_file, encoding="utf-8")],
        force=True,
    )


def main() -> None:
    app_dir = _get_app_data_dir()
    data_file = app_dir / "attendance.json"
    log_file = app_dir / "app.log"

    configure_logging(log_file)
    app = AttendanceTrackerWindow(data_file=data_file)
    app.mainloop()


if __name__ == "__main__":
    main()