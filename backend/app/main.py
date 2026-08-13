from fastapi import FastAPI

from . import config

app = FastAPI(title="hindi ocr studio", version="0.1.0")


@app.get("/api/health")
async def health():
    return {"ok": True}
