"""sqlite job registry + single worker + ws pub/sub. on boot, jobs stuck in
queued/processing get marked interrupted so the frontend can offer a resume."""
import json
import shutil
import sqlite3
import threading
import time
import uuid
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
        self._subs = {}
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

    def sub(self, jid, q):
        with self._lk:
            self._subs.setdefault(jid, set()).add(q)

    def unsub(self, jid, q):
        with self._lk:
            s = self._subs.get(jid)
            if s:
                s.discard(q)
                if not s:
                    self._subs.pop(jid, None)

    def pub(self, jid, ev):
        with self._lk:
            subs = list(self._subs.get(jid, ()))
        for q in subs:
            q.put_nowait(ev)


class Mgr:
    # one job at a time - vram
    def __init__(self, pipe):
        self.store = Store()
        self.pipe = pipe
        self._q = []
        self._cur = None
        self._cv = threading.Condition()
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while True:
            with self._cv:
                while not self._q:
                    self._cv.wait()
                jid, resume = self._q.pop(0)
                self._cur = jid
            try:
                self._run(jid, resume)
            except Exception as e:  # noqa: BLE001
                self.store.update(jid, status="failed", error=str(e), stage="failed", finished=_now())
                self.store.pub(jid, {"type": "failed", "error": str(e)})
            finally:
                with self._cv:
                    self._cur = None

    def _run(self, jid, resume):
        job = self.store.get(jid)
        jd = Path(job["dir"])
        ext = Path(job["name"]).suffix or ""
        src = jd / f"source{ext}"
        if not src.exists():
            cands = sorted(jd.glob("source*"))
            if not cands:
                raise FileNotFoundError(f"source missing: {src}")
            src = cands[0]
        self.store.update(jid, status="processing", stage="loading", error=None, finished=None)

        def on_prog(page, total, stage, pct, text):
            # persist at page boundaries so restart shows real progress
            if stage in ("done", "complete"):
                self.store.update(jid, stage=stage, pages_done=page, pages_total=total, progress=round(pct, 1))
            else:
                self.store.update(jid, stage=stage, pages_total=total, progress=round(pct, 1))
            self.store.pub(jid, {"type": "progress", "page": page, "total": total, "stage": stage, "pct": round(pct, 1)})

        out = self.pipe.convert(src, progress=on_prog)

        pd = jd / "pages"
        pd.mkdir(exist_ok=True)
        pfiles = []
        for n, md in enumerate(out["pages"], start=1):
            p = pd / f"{n:03d}.md"
            p.write_text(md, encoding="utf-8")
            pfiles.append(p.name)
            imgs = out.get("page_images")
            if imgs and n - 1 < len(imgs):
                try:
                    shutil.copyfile(imgs[n - 1], pd / f"{n:03d}.png")
                except Exception:  # noqa: BLE001
                    pass
            self.store.pub(jid, {"type": "page_done", "page": n, "pages": pfiles})

        (jd / "transcript.md").write_text(out["transcript"], encoding="utf-8")
        self.store.update(jid, status="done", stage="complete", progress=100.0,
                          pages_total=len(out["pages"]), pages_done=len(out["pages"]), finished=_now())
        self.store.pub(jid, {"type": "done", "elapsed_s": out["elapsed_s"], "pages": len(out["pages"])})

    def enqueue(self, name, upload):
        job = self.store.create(name)
        jd = Path(job["dir"])
        ext = upload.suffix or Path(name).suffix or ""
        (jd / f"source{ext}").write_bytes(upload.read_bytes())
        with self._cv:
            self._q.append((job["id"], False))
            self._cv.notify()
        return job

    def resume(self, jid):
        with self._cv:
            job = self.store.get(jid)
            if not job or job["status"] not in ("interrupted", "failed", "done"):
                return False
            self.store.update(jid, status="queued", stage="queued", progress=0.0,
                              pages_done=0, error=None, finished=None)
            self._q.append((jid, True))
            self._cv.notify()
        return True
