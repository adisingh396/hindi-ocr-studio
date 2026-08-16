"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { gsap } from "gsap";

// same-origin via next rewrites in next.config.mjs -> backend on :8077
const API = "";
const WS = (typeof window !== "undefined" && location.protocol === "https:" ? "wss" : "ws") + "://" + (typeof window !== "undefined" ? location.host : "localhost:3000");

const STAGE = {
  queued: "queued",
  loading: "loading models",
  render: "rendering pages",
  ocr: "OCR: PaddleOCR",
  fixer: "fixing: SymSpell",
  mt5: "correcting: mT5",
  done: "done",
  complete: "complete",
};

export default function Home() {
  const [jobs, setJobs] = useState([]);
  const [active, setActive] = useState(null);
  const [pages, setPages] = useState([]);
  const [drag, setDrag] = useState(false);
  const [uploading, setUploading] = useState(false);
  const fileRef = useRef(null);
  const wsRef = useRef(null);
  const heroRef = useRef(null);

  useEffect(() => {
    gsap.fromTo(
      heroRef.current.querySelectorAll(".reveal"),
      { y: 40, opacity: 0 },
      { y: 0, opacity: 1, stagger: 0.08, duration: 0.8, ease: "power3.out" }
    );
  }, []);

  const loadJobs = useCallback(async () => {
    try {
      const r = await fetch(`${API}/api/jobs`);
      setJobs((await r.json()).jobs || []);
    } catch (e) {
      console.log("failed to load jobs", e);
    }
  }, []);

  const loadPages = useCallback(async (jid) => {
    try {
      const r = await fetch(`${API}/api/jobs/${jid}`);
      const job = await r.json();
      const list = await Promise.all(
        (job.pages || []).map(async (name) => {
          const [md, png] = await Promise.all([
            fetch(`${API}/api/jobs/${jid}/pages/${name}`).then((x) => x.text()),
            fetch(`${API}/api/jobs/${jid}/pages/${name.replace(/\.md$/, ".png")}`)
              .then((x) => (x.ok ? x.url : null))
              .catch(() => null),
          ]);
          return { name, md, png };
        })
      );
      setPages(list);
    } catch {
      setPages([]);
    }
  }, []);

  const sub = useCallback(
    (jid) => {
      wsRef.current?.close();
      const ws = new WebSocket(`${WS}/ws/jobs/${jid}`);
      wsRef.current = ws;
      ws.onmessage = async (ev) => {
        const m = JSON.parse(ev.data);
        if (m.type === "snapshot") setActive(m.job);
        else if (m.type === "progress")
          setActive((cur) => ({ ...(cur || {}), id: jid, progress: m.pct, stage: m.stage, pages_total: m.total }));
        if (m.type === "done" || m.type === "failed") {
          await loadPages(jid);
          await loadJobs();
        }
        if (m.type === "page_done") await loadPages(jid);
      };
    },
    [loadJobs, loadPages]
  );

  const startJob = async (file) => {
    if (!file) return;
    setUploading(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      const r = await fetch(`${API}/api/jobs`, { method: "POST", body: fd });
      if (!r.ok) throw new Error(`upload failed: HTTP ${r.status}`);
      const job = await r.json();
      setActive(job);
      setPages([]);
      sub(job.id);
      await loadJobs();
    } catch (e) {
      console.error(e);
      setActive({ status: "failed", error: String(e.message || e) });
    } finally {
      setUploading(false);
    }
  };

  const onDrop = (e) => {
    e.preventDefault();
    setDrag(false);
    const f = e.dataTransfer.files?.[0];
    if (f) startJob(f);
  };

  const selectJob = async (job) => {
    const r = await fetch(`${API}/api/jobs/${job.id}`);
    const fresh = await r.json();
    setActive(fresh);
    // done jobs never fire ws events again, so load pages directly
    if (fresh.status === "done" || fresh.status === "failed") {
      setPages([]);
      await loadPages(job.id);
    } else {
      setPages([]);
    }
    sub(job.id);
  };

  const resume = async (jid) => {
    await fetch(`${API}/api/jobs/${jid}/resume`, { method: "POST" });
    setActive(await (await fetch(`${API}/api/jobs/${jid}`)).json());
    setPages([]);
    sub(jid);
  };

  useEffect(() => () => wsRef.current?.close(), []);

  const running = active && ["queued", "processing"].includes(active.status);

  return (
    <div className="container">
      <header ref={heroRef} style={{ padding: "4rem 0 3rem", borderBottom: "1px solid #1a1614" }}>
        <p className="mono">PaddleOCR · SymSpell · mT5-small</p>
        <h1 className="reveal" style={{ marginTop: "0.5rem" }}>
          Hindi OCR <span className="accent">Studio</span>
        </h1>
        <p className="reveal" style={{ marginTop: "1.25rem", maxWidth: "42rem" }}>
          Drop a PDF or image and watch it turn into clean Hindi + English text in
          real time — per-page previews and a full transcript, corrected in three stages.
        </p>
      </header>

      <main style={{ paddingTop: "2.5rem" }}>
        <section>
          <p className="mono" style={{ marginBottom: "0.75rem" }}>
            01 — Submit
          </p>
          <div
            className={`dropzone ${drag ? "dragging" : ""}`}
            onClick={() => fileRef.current?.click()}
            onDragOver={(e) => {
              e.preventDefault();
              setDrag(true);
            }}
            onDragLeave={() => setDrag(false)}
            onDrop={onDrop}
          >
            <input
              ref={fileRef}
              type="file"
              accept=".pdf,.png,.jpg,.jpeg,.webp,.tif,.tiff"
              hidden
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) startJob(f);
                e.target.value = "";
              }}
            />
            <div className="big">
              {uploading ? (
                <>
                  <span className="spin" style={{ marginRight: "0.75rem" }} />
                  Uploading…
                </>
              ) : (
                <>Drop your document here</>
              )}
            </div>
            <p className="mono" style={{ marginTop: "1rem" }}>
              or click to browse · PDF · PNG · JPG · TIF
            </p>
          </div>
        </section>

        {active && (
          <section style={{ marginTop: "3rem" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", gap: "1rem", flexWrap: "wrap" }}>
              <p className="mono">02 — Job {active.id}</p>
              <p className="mono">
                {active.name} · {STAGE[active.stage] || active.stage} ·{" "}
                <span className="accent">{Math.round(active.progress || 0)}%</span>
                {active.pages_total > 0 && ` · ${active.pages_done || 0}/${active.pages_total} pages`}
              </p>
            </div>
            <div className="progress-bar" style={{ marginTop: "1rem" }}>
              <div className="fill" style={{ width: `${active.progress || 0}%` }} />
            </div>

            {active.status === "failed" && (
              <p style={{ marginTop: "1.5rem", color: "#ff3d33" }}>{active.error}</p>
            )}
            {active.status === "interrupted" && (
              <div style={{ marginTop: "1.5rem" }}>
                <p>This job was interrupted by a restart. You can pick it up where it left off.</p>
                <button className="btn" style={{ marginTop: "1rem" }} onClick={() => resume(active.id)}>
                  Resume job
                </button>
              </div>
            )}
          </section>
        )}

        {pages.length > 0 && (
          <section style={{ marginTop: "3rem" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", gap: "1rem", flexWrap: "wrap" }}>
              <p className="mono">03 — Pages ({pages.length})</p>
              <div style={{ display: "flex", gap: "0.75rem" }}>
                <a
                  className="btn ghost"
                  style={{ textDecoration: "none" }}
                  href={`${API}/api/jobs/${active.id}/transcript`}
                  download="transcript.md"
                >
                  Download transcript
                </a>
                <button
                  className="btn ghost"
                  onClick={async () => {
                    const r = await fetch(`${API}/api/jobs/${active.id}/transcript`);
                    await navigator.clipboard.writeText(await r.text());
                  }}
                >
                  Copy transcript
                </button>
              </div>
            </div>
            <div className="grid" style={{ marginTop: "1.25rem", gridTemplateColumns: "repeat(auto-fill, minmax(340px, 1fr))" }}>
              {pages.map((pg, i) => (
                <div key={pg.name} className="page-card fade-in">
                  <p className="mono" style={{ marginBottom: "0.75rem" }}>
                    page {String(i + 1).padStart(3, "0")}
                  </p>
                  {pg.png && <img className="thumb" src={pg.png} alt={`page ${i + 1}`} />}
                  <pre style={{ marginTop: "0.75rem" }}>{pg.md}</pre>
                </div>
              ))}
            </div>
          </section>
        )}

        <section style={{ marginTop: "3rem" }}>
          <p className="mono">04 — History</p>
          <div className="grid" style={{ marginTop: "1rem" }}>
            {jobs.map((j) => (
              <button
                key={j.id}
                className="btn ghost"
                style={{ display: "flex", justifyContent: "space-between", alignItems: "center", width: "100%", textAlign: "left" }}
                onClick={() => selectJob(j)}
              >
                <span>
                  {j.name} <span className="mono" style={{ marginLeft: "0.75rem" }}>{j.id}</span>
                </span>
                <span className="mono">
                  {j.status} · {Math.round(j.progress || 0)}%
                  {j.status === "interrupted" && " · resume available"}
                </span>
              </button>
            ))}
          </div>
        </section>

        <footer style={{ marginTop: "4rem", paddingTop: "1.5rem", borderTop: "1px solid #1a1614" }}>
          <p className="mono">hindi-ocr-studio · 3-stage correction pipeline</p>
        </footer>
      </main>
    </div>
  );
}