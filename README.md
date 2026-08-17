# Hindi OCR Studio

Real-time Hindi + English OCR for PDFs and images: PaddleOCR → SymSpell → mT5 post-correction. Upload a document, watch pages come in live, copy the transcript.

## Layout

```
backend/          fastapi app
  app/config.py     paths + env overrides
  app/pipeline.py   3-stage pipeline
  app/jobs.py       job store + worker + ws
  app/main.py       routes + websocket
  data/             symspell frequency dictionary
frontend/         next.js 15
```

## Run it

Backend (Python 3.11+):

```powershell
cd backend
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python -m uvicorn app.main:app --port 8077
```

Frontend:

```powershell
cd frontend
npm install
npm run dev
```

Open http://localhost:3000. The frontend proxies `/api` and `/ws` to the backend (see `next.config.mjs`, or set `API_ORIGIN`).

## Config

Everything is optional (sane defaults in `app/config.py`, or copy `.env.example`):

| var | default | what |
|---|---|---|
| `MT5_MODEL_DIR` | `backend/models/mt5-ocr-hi` | mt5 corrector checkpoint (~1.1GB, not committed) |
| `OCR_WORKSPACE` | `C:\Users\zendrix\...\4weeksgrind\ocr` | folder with the paddle venv + `paddle_ocr.py` wrapper |
| `OCR_DEVICE` | `cuda` | `cuda` or `cpu` |
| `USE_FIXER` / `USE_MT5` | `1` | set `0` to skip a stage |
| `MT5_GATE` | `0.95` | only correct lines paddle is less confident about |

PaddleOCR runs as a subprocess in its own venv (its CUDA libs can't share a process with torch). The wrapper script lives in the OCR workspace — see `ocr/paddle_ocr.py` there.

## API

- `POST /api/jobs` — upload PDF/image → job id
- `GET /api/jobs` / `GET /api/jobs/{id}` — status, progress, pages
- `POST /api/jobs/{id}/resume` — re-run an interrupted job
- `GET /api/jobs/{id}/transcript` — full markdown transcript
- `GET /api/jobs/{id}/pages/{file}` — per-page `.md` / `.png`
- `WS /ws/jobs/{id}` — progress + page events
- `GET /api/health`

Jobs run one at a time; the rest queue. Stuck jobs are recoverable after a restart (the UI offers resume).