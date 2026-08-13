import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUN = ROOT / "runtime"
UP = RUN / "uploads"
JOBS = RUN / "jobs"
DB = RUN / "jobs.db"

for d in (UP, JOBS):
    d.mkdir(parents=True, exist_ok=True)
