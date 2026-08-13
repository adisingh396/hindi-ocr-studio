import uuid
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile

from . import config
from .jobs import Mgr

app = FastAPI(title="hindi ocr studio", version="0.1.0")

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


@app.delete("/api/jobs/{job_id}")
async def delete_job(job_id: str):
    get_mgr().store.delete(job_id)
    return {"ok": True}


@app.get("/api/health")
async def health():
    return {"ok": True}
