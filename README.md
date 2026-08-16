# Hindi OCR Studio

Real-time Hindi + English OCR for PDFs and images: PaddleOCR + SymSpell + mT5 post-correction. Upload a document, watch pages come in live, copy the transcript.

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
