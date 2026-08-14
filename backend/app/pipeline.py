# paddle runs in its own venv (cuda dlls clash with torch on windows) so we shell out.
# docling was dropped: heron layout model wants transformers 5.x which breaks mt5.
import fitz
import json
import os
import subprocess
from pathlib import Path

from . import config

DPI = 150


def render_pages(src: Path, out_dir: Path):
    out_dir.mkdir(parents=True, exist_ok=True)
    if src.suffix.lower() == ".pdf":
        doc = fitz.open(str(src))
        out = []
        for i, page in enumerate(doc, start=1):
            pix = page.get_pixmap(dpi=DPI)
            png = out_dir / f"{i:03d}.png"
            pix.save(str(png))
            out.append(png)
        doc.close()
        return out
    # single image = one page
    import PIL.Image

    png = out_dir / "001.png"
    with PIL.Image.open(src) as im:
        im.convert("RGB").save(png, "PNG")
    return [png]


def _paddle_env():
    env = dict(os.environ)
    env.setdefault("PYTHONIOENCODING", "utf-8")  # devanagari dies on cp1252 stdout
    sep = ";" if os.name == "nt" else ":"
    clean = [p for p in env.get("PATH", "").split(sep) if "CUDA" not in p and "Nsight" not in p]
    if os.name == "nt":
        base = config.PAD_PY.parent.parent / "Lib" / "site-packages"
        env["PATH"] = sep.join([
            str(base / "nvidia" / "cublas" / "bin"),
            str(base / "nvidia" / "cudnn" / "bin"),
            *clean,
        ])
    else:
        env["PATH"] = sep.join(clean)
    return env


class Paddle:
    def __init__(self, lang=None, limit_side=None):
        self.lang = lang or config.PAD_LANG
        self.limit_side = limit_side or config.PAD_SIDE
        if not config.PAD_PY.exists():
            raise FileNotFoundError(f"paddle venv python not found: {config.PAD_PY}")
        if not config.PAD_SCRIPT.exists():
            raise FileNotFoundError(f"paddle_ocr.py not found: {config.PAD_SCRIPT}")

    def run(self, imgs):
        """(lines_per_img, scores_per_img)"""
        if not imgs:
            return [], []
        tmp = config.RUN / "tmp"
        tmp.mkdir(parents=True, exist_ok=True)
        lst = tmp / f".paddle_batch_{os.getpid()}.txt"
        raw = tmp / f".paddle_batch_{os.getpid()}.json"
        sc = tmp / f".paddle_batch_{os.getpid()}.scores.json"
        lst.write_text("\n".join(str(p) for p in imgs), encoding="utf-8")
        cmd = [
            str(config.PAD_PY), "-u", str(config.PAD_SCRIPT),
            "--list", str(lst), "--json", str(raw),
            "--json-scores", str(sc),
            "--lang", self.lang, "--limit-side", str(self.limit_side),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                              env=_paddle_env(), timeout=1800)
        if proc.returncode != 0:
            raise RuntimeError(f"paddle died ({proc.returncode}): {proc.stderr[-1500:]}")
        lm = json.loads(raw.read_text(encoding="utf-8"))
        sm = json.loads(sc.read_text(encoding="utf-8"))
        lines, scores = [], []
        for p in imgs:
            k = str(p)
            lines.append(lm.get(k, []))
            scores.append(sm.get(k, []))
        return lines, scores
