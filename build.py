from __future__ import annotations

from pathlib import Path
import subprocess
import sys


def main() -> None:
    project_root = Path(__file__).resolve().parent
    entry_script = project_root / "main.py"
    icon_path = project_root / "assets" / "app.ico"

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--windowed",  # No console window behind the GUI
        "--onefile",  # Single portable executable
        "--name",
        "AttendanceTrackerAI",
    ]

    if icon_path.exists():
        cmd.extend(["--icon", str(icon_path)])

    cmd.append(str(entry_script))

    print("Building standalone application...")
    subprocess.run(cmd, check=True, cwd=project_root)
    print(f"\nBuild complete! Check: {project_root / 'dist'}")


if __name__ == "__main__":
    main()