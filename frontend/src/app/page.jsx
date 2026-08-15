"use client";

import { useEffect, useRef, useState } from "react";

export default function Page() {
  const [busy, setBusy] = useState(false);
  const [job, setJob] = useState(null);
  const [pages, setPages] = useState([]);
  const input = useRef(null);
  const wsRef = useRef(null);

  useEffect(() => {
    return () => wsRef.current?.close();
  }, []);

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
      connect(j.id);
    } catch (e) {
      console.error(e);
    } finally {
      setBusy(false);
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
      if (m.type === "done") setJob((prev) => ({ ...prev, status: "done", stage: "complete", progress: 100 }));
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
    </main>
  );
}
