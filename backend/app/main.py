import asyncio
import uuid
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from . import config
from .jobs import Mgr

app = FastAPI(title="hindi ocr studio", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

_mgr: Mgr | None = None


def get_mgr() -> Mgr:
    global _mgr
    if _mgr is None:
        _mgr = Mgr(pipe=None)
    return _mgr


def job_dir(jid: str) -> Path:
    job = get_mgr().store.get(jid)
    if not job:
        raise HTTPException(404, "job not found")
    return Path(job["dir"])


@app.post("/api/jobs")
async def create_job(file: UploadFile = File(...)):
    if not file.filename:
        raise HTTPException(400, "no file")
    ext = Path(file.filename).suffix.lower()
    if ext not in (".pdf", ".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff"):
        raise HTTPException(400, f"unsupported file type: {ext}")
    data = await file.read()
    if not data:
        raise HTTPException(400, "empty file")
    upload = config.UP / f"{uuid.uuid4().hex[:8]}{ext}"
    upload.write_bytes(data)
    job = get_mgr().enqueue(file.filename, upload)
    return {"id": job["id"], "name": job["name"], "status": job["status"]}


@app.get("/api/jobs")
async def list_jobs(limit: int = 20):
    return {"jobs": get_mgr().store.list(limit)}


@app.get("/api/jobs/{job_id}")
async def get_job(job_id: str):
    job = get_mgr().store.get(job_id)
    if not job:
        raise HTTPException(404, "job not found")
    return job


@app.post("/api/jobs/{job_id}/resume")
async def resume_job(job_id: str):
    ok = get_mgr().resume(job_id)
    if not ok:
        raise HTTPException(409, "job is not resumable")
    return {"ok": True}


@app.delete("/api/jobs/{job_id}")
async def delete_job(job_id: str):
    get_mgr().store.delete(job_id)
    return {"ok": True}


@app.get("/api/health")
async def health():
    return {"ok": True}


@app.websocket("/ws/jobs/{job_id}")
async def job_ws(ws: WebSocket, job_id: str):
    await ws.accept()
    store = get_mgr().store
    job = store.get(job_id)
    if not job:
        await ws.send_json({"type": "error", "error": "job not found"})
        await ws.close()
        return
    q: asyncio.Queue = asyncio.Queue()
    store.sub(job_id, q)
    await ws.send_json({"type": "snapshot", "job": job})
    try:
        while True:
            try:
                ev = await asyncio.wait_for(q.get(), timeout=15)
                await ws.send_json(ev)
            except asyncio.TimeoutError:
                await ws.send_json({"type": "ping"})
    except WebSocketDisconnect:
        pass
    finally:
        store.unsub(job_id, q)
