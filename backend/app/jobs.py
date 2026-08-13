import sqlite3, threading, uuid
from datetime import datetime, timezone
from pathlib import Path

from . import config


def _now():
    return datetime.now(timezone.utc).isoformat()


def _conn():
    c = sqlite3.connect(config.DB, check_same_thread=False)
    c.row_factory = sqlite3.Row
    return c


class Store:
    def __init__(self):
        self._lk = threading.Lock()
        self._init()

    def _init(self):
        with self._lk, _conn() as c:
            c.execute(
                """CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    status TEXT NOT NULL,
                    progress REAL NOT NULL DEFAULT 0,
                    stage TEXT,
                    pages_total INTEGER NOT NULL DEFAULT 0,
                    pages_done INTEGER NOT NULL DEFAULT 0,
                    error TEXT,
                    created TEXT NOT NULL,
                    updated TEXT NOT NULL,
                    finished TEXT,
                    dir TEXT NOT NULL
                )"""
            )
            c.execute("UPDATE jobs SET status='interrupted', updated=? WHERE status IN ('queued','processing')", (_now(),))
            c.commit()

    def create(self, name):
        jid = uuid.uuid4().hex[:12]
        d = config.JOBS / jid
        d.mkdir(parents=True, exist_ok=True)
        row = {
            "id": jid, "name": name, "status": "queued", "progress": 0.0,
            "stage": "queued", "pages_total": 0, "pages_done": 0,
            "error": None, "created": _now(), "updated": _now(),
            "finished": None, "dir": str(d),
        }
        with self._lk, _conn() as c:
            c.execute(
                "INSERT INTO jobs (id,name,status,progress,stage,pages_total,pages_done,error,created,updated,finished,dir)"
                " VALUES (:id,:name,:status,:progress,:stage,:pages_total,:pages_done,:error,:created,:updated,:finished,:dir)",
                row,
            )
            c.commit()
        return row

    def update(self, jid, **fields):
        fields["updated"] = _now()
        with self._lk, _conn() as c:
            c.execute(
                f"UPDATE jobs SET {','.join(f'{k}=?{i+1}' for i, k in enumerate(fields))} WHERE id=?",
                (*fields.values(), jid),
            )
            c.commit()

    def get(self, jid):
        with self._lk, _conn() as c:
            row = c.execute("SELECT * FROM jobs WHERE id=?", (jid,)).fetchone()
        return dict(row) if row else None

    def list(self, limit=20):
        with self._lk, _conn() as c:
            rows = c.execute("SELECT * FROM jobs ORDER BY created DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    def delete(self, jid):
        with self._lk, _conn() as c:
            c.execute("DELETE FROM jobs WHERE id=?", (jid,))
            c.commit()
