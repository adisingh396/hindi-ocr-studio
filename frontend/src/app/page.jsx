"use client";

import { useRef, useState } from "react";

export default function Page() {
  const [busy, setBusy] = useState(false);
  const input = useRef(null);

  async function onFile(f) {
    if (!f) return;
    setBusy(true);
    try {
      const fd = new FormData();
      fd.append("file", f);
      // same-origin via next rewrites in next.config.mjs -> backend on :8077
      const r = await fetch("/api/jobs", { method: "POST", body: fd });
      if (!r.ok) throw new Error(`upload failed: http ${r.status}`);
      const j = await r.json();
      console.log("job created", j);
    } catch (e) {
      console.error(e);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main>
      <h1>hindi ocr studio</h1>
      <input ref={input} type="file" hidden onChange={(e) => onFile(e.target.files?.[0])} />
      <button disabled={busy} onClick={() => input.current?.click()}>
        {busy ? "uploading..." : "pick a file"}
      </button>
    </main>
  );
}
