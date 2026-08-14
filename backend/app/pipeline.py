# paddle -> symspell -> mt5. docling was dropped: heron layout model wants
# transformers 5.x which breaks the mt5 corrector (4.48.x).
import fitz
import json
import os
import re
import subprocess
import unicodedata
from pathlib import Path

from . import config

DPI = 150

# glyph confusions the fixer can trust
PAIRS = {
    frozenset({"à¤¨", "à¤£"}),
    frozenset({"à¤®", "à¤­"}),
    frozenset({"à¤œ", "à¤"}),
    frozenset({"à¤µ", "à¤¬"}),
    frozenset({"à¤¸", "à¤¶"}),
    frozenset({"à¤‡", "à¤ˆ"}),
    frozenset({"à¤‰", "à¤Š"}),
    frozenset({"à¤•", "à¤–"}),
    frozenset({"à¤—", "à¤˜"}),
    frozenset({"à¤¤", "à¤¦"}),
    frozenset({"à¤š", "à¤›"}),
}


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


class Fixer:
    def __init__(self, dict_path, max_ed: int = 1, min_freq: int = 2):
        from symspellpy import SymSpell, Verbosity

        self.max_ed = max_ed
        self.min_freq = min_freq
        self._sym = SymSpell(max_dictionary_edit_distance=2, prefix_length=7)
        ok = self._sym.load_dictionary(str(dict_path), term_index=1, count_index=0,
                                       separator="\t", encoding="utf-8")
        if not ok:
            raise FileNotFoundError(f"failed to load dictionary: {dict_path}")
        self._freq = dict(self._sym.words)
        self._verb = Verbosity.CLOSEST

    def _suggest(self, tok):
        sugg = self._sym.lookup(tok, verbosity=self._verb,
                                max_edit_distance=self.max_ed, include_unknown=True)
        out = []
        for s in sugg:
            if s.term == tok:
                continue
            if s.term not in self._freq or self._freq[s.term] < self.min_freq:
                continue
            pen = 0.0
            if s.distance >= 2:
                pen += 1.5
            if not self._plausible(tok, s.term):
                pen += 0.5
            out.append((s.term, s.distance, pen, s.count))
        out.sort(key=lambda x: (x[1] + x[2], -x[3]))
        return out[0] if out else None

    @staticmethod
    def _plausible(src, dst):
        if len(src) != len(dst):
            return True
        diffs = [(a, b) for a, b in zip(src, dst) if a != b]
        return len(diffs) == 1 and frozenset(diffs[0]) in PAIRS

    def fix_line(self, ln):
        res, pos = [], 0
        for m in re.finditer(r"[\u0900-\u097F]+", ln):
            tok = m.group(0)
            res.append(ln[pos:m.start()])
            if tok not in self._freq and len(tok) >= 2:
                fixed = self._suggest(tok)
                if fixed:
                    tok = fixed[0]
            res.append(tok)
            pos = m.end()
        res.append(ln[pos:])
        return "".join(res)

    def fix_text(self, text):
        text = unicodedata.normalize("NFC", text)
        return "\n".join(self.fix_line(ln) for ln in text.splitlines())
