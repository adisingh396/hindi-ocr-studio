import os
import platform
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

RUN = ROOT / "runtime"
UP = RUN / "uploads"
JOBS = RUN / "jobs"
DB = RUN / "jobs.db"

# paddle lives in its own venv (cuda dlls clash with torch on windows) so we shell out
WS = Path(os.environ.get("OCR_WORKSPACE", r"C:\Users\zendrix\Documents\Programming\Dev\4weeksgrind\ocr"))
PAD_PY = Path(os.environ.get(
    "PADDLE_PYTHON",
    WS / (".venv-paddle/Scripts/python.exe" if platform.system() == "Windows" else ".venv-paddle/bin/python"),
))
PAD_SCRIPT = Path(os.environ.get("PADDLE_SCRIPT", WS / "paddle_ocr.py"))
PAD_LANG = os.environ.get("PADDLE_LANG", "hi")
PAD_SIDE = int(os.environ.get("PADDLE_LIMIT_SIDE", "1536"))

for d in (UP, JOBS):
    d.mkdir(parents=True, exist_ok=True)
