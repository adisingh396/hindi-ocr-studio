"use client";

import { useCallback, useEffect, useRef, useState } from "react";

export default function Page() {
  const [busy, setBusy] = useState(false);
  const [job, setJob] = useState(null);
  const [pages, setPages] = useState([]);
  const [history, setHistory] = useState([]);
  const input = useRef(null);
  const wsRef = useRef(null);

  useEffect(() => {
    loadJobs();
    return () => wsRef.current?.close();
  }, []);

  async function loadJobs() {
    try {
      const r = await fetch("/api/jobs");
      const data = await r.json();
      setHistory(data.jobs);
    } catch (e) {
      console.log("failed to load jobs", e);
    }
  }

  async function onFile(f) {
    if (!f) return;
    setBusy(true);
    try {
      const fd = new FormData();
      fd.append("file", f);
      const r = await fetch("/api/jobs", { method: "POST", body: fd });
      if (!r.ok) throw new Error(`upload failed: http ${r.status}`);
      const j = await r.json();
      const full = await (await fetch(`/api/jobs/${j.id}`)).json();
      setJob(full);
      setPages([]);
      connect(j.id);
      loadJobs();
    } catch (e) {
      console.error(e);
    } finally {
      setBusy(false);
    }
  }

  async function select(id) {
    wsRef.current?.close();
    const full = await (await fetch(`/api/jobs/${id}`)).json();
    setJob(full);
    setPages([]);
    if (full.status === "processing" || full.status === "queued") {
      connect(id);
    }
  }

  function connect(id) {
    wsRef.current?.close();
    const ws = new WebSocket(`/ws/jobs/${id}`);
    wsRef.current = ws;
    ws.onmessage = (ev) => {
      const m = JSON.parse(ev.data);
      if (m.type === "snapshot" || m.type === "progress") {
        setJob((prev) => ({ ...(prev ?? {}), ...m.job, progress: m.job?.progress ?? m.pct ?? prev?.progress }));
      }
      if (m.type === "page_done") setPages(m.pages);
      if (m.type === "done") {
        setJob((prev) => ({ ...prev, status: "done", stage: "complete", progress: 100 }));
        loadJobs();
      }
      if (m.type === "failed") setJob((prev) => ({ ...prev, status: "failed", stage: "failed", error: m.error }));
    };
  }

  async function copyTranscript() {
    const r = await fetch(`/api/jobs/${job.id}/transcript`);
    const txt = await r.text();
    await navigator.clipboard.writeText(txt);
  }

  return (
    <main>
      <h1>hindi ocr studio</h1>
      <input ref={input} type="file" hidden onChange={(e) => onFile(e.target.files?.[0])} />
      <button disabled={busy} onClick={() => input.current?.click()}>
        {busy ? "uploading..." : "pick a file"}
      </button>

      {job && (
        <section className="job">
          <div className="job-row">
            <span>{job.name}</span>
            <span className="stage">{job.stage ?? job.status}</span>
          </div>
          <div className="bar">
            <div className="fill" style={{ width: `${job.progress ?? 0}%` }} />
          </div>
          <span className="pct">{Math.round(job.progress ?? 0)}%</span>
          {job.status === "done" && (
            <div className="actions">
              <button onClick={copyTranscript}>copy transcript</button>
              <a className="btn" href={`/api/jobs/${job.id}/transcript`} download>
                download
              </a>
            </div>
          )}
        </section>
      )}

      {pages.length > 0 && (
        <section className="pages">
          <h2>pages</h2>
          {pages.map((p, i) => (
            <article key={p} className="page">
              <div className="page-head">
                <span>page {i + 1}</span>
                <a href={`/api/jobs/${job?.id}/pages/${p}`}>md</a>
                <a href={`/api/jobs/${job?.id}/pages/${p.replace(".md", ".png")}`}>png</a>
              </div>
              <img src={`/api/jobs/${job?.id}/pages/${p.replace(".md", ".png")}`} alt={`page ${i + 1}`} />
            </article>
          ))}
        </section>
      )}

      {history.length > 0 && (
        <section className="history">
          <h2>history</h2>
          {history.map((h) => (
            <div key={h.id} className="hist-row" onClick={() => select(h.id)}>
              <span>{h.name}</span>
              <span className="stage">{h.status}</span>
            </div>
          ))}
        </section>
      )}
    </main>
  );
}
