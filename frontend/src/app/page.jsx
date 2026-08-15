"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import gsap from "gsap";
import Lenis from "lenis";

export default function Page() {
  const [busy, setBusy] = useState(false);
  const [job, setJob] = useState(null);
  const [pages, setPages] = useState([]);
  const [history, setHistory] = useState([]);
  const input = useRef(null);
  const wsRef = useRef(null);
  const heroRef = useRef(null);

  useEffect(() => {
    loadJobs();
    const lenis = new Lenis({ smoothWheel: true });
    const raf = (t) => {
      lenis.raf(t);
      requestAnimationFrame(raf);
    };
    requestAnimationFrame(raf);
    gsap.from(heroRef.current, { opacity: 0, y: 24, duration: 0.8, ease: "power3.out" });
    return () => {
      lenis.destroy();
      wsRef.current?.close();
    };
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
    // done jobs never fire ws events again, so load pages directly
    if (full.status === "done") {
      const r = await fetch(`/api/jobs/${id}`);
      const data = await r.json();
      setPages(data.pages ?? []);
    } else {
      setPages([]);
      connect(id);
    }
  }

  async function resume(id) {
    try {
      await fetch(`/api/jobs/${id}/resume`, { method: "POST" });
      setJob((prev) => ({ ...prev, status: "queued", stage: "queued", error: null }));
      connect(id);
    } catch (e) {
      console.error(e);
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
      <header ref={heroRef}>
        <h1>hindi ocr studio</h1>
        <p className="sub">pdf / image in, clean devanagari text out</p>
      </header>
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
          {(job.status === "interrupted" || job.status === "failed") && (
            <button onClick={() => resume(job.id)}>resume</button>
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
