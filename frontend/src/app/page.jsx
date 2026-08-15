"use client";

import { useEffect, useRef, useState } from "react";

const STAGES = ["queued", "loading", "render", "ocr", "fixer", "mt5", "done", "complete", "failed", "interrupted"];

export default function Page() {
  const [busy, setBusy] = useState(false);
  const [job, setJob] = useState(null);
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
      if (m.type === "done") setJob((prev) => ({ ...prev, status: "done", stage: "complete", progress: 100 }));
      if (m.type === "failed") setJob((prev) => ({ ...prev, status: "failed", stage: "failed", error: m.error }));
    };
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
        </section>
      )}
    </main>
  );
}
