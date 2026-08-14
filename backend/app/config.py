import os
import platform
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# model weights not committed (1.1gb). point MT5_MODEL_DIR at your copy.
MODEL = Path(os.environ.get("MT5_MODEL_DIR", ROOT / "models" / "mt5-ocr-hi"))
DICT = Path(os.environ.get("HINDI_DICT", ROOT / "data" / "hindi_words.tsv"))

RUN = ROOT / "runtime"
UP = RUN / "uploads"
JOBS = RUN / "jobs"
DB = RUN / "jobs.db"

DEVICE = os.environ.get("OCR_DEVICE", "cuda")
USE_FIXER = os.environ.get("USE_FIXER", "1") != "0"
USE_MT5 = os.environ.get("USE_MT5", "1") != "0"
GATE = float(os.environ.get("MT5_GATE", "0.95"))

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
