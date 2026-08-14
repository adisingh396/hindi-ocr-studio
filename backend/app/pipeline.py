# paddle -> symspell -> mt5. docling was dropped: heron layout model wants
# transformers 5.x which breaks the mt5 corrector (4.48.x).
import fitz
import json
import os
import re
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

os.environ.setdefault("TORCH_COMPILE_DISABLE", "1")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

import torch

from . import config

DEV = re.compile(r"[\u0900-\u097F]")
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


class Corr:
    # prompt: "correct OCR: {line}" - training used no context
    MIN_DEV = 0.5
    MAX_LEN = 120
    MAX_DIV = 0.2

    def __init__(self, model_dir, device="cuda", batch=16, max_new=128, gate=1.0):
        from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

        self.tok = AutoTokenizer.from_pretrained(str(model_dir), local_files_only=True)
        self.model = AutoModelForSeq2SeqLM.from_pretrained(str(model_dir), local_files_only=True)
        self.dev = device if (device == "cuda" and torch.cuda.is_available()) else "cpu"
        self.model.to(self.dev).eval()
        self.batch = batch
        self.max_new = max_new
        self.gate = gate  # skip lines paddle is confident about
        self.rep_pen = 1.3
        self.no_rep = 3

    @staticmethod
    def _dev_ratio(ln):
        n_dev = len(DEV.findall(ln))
        n_tot = len([ch for ch in ln if ch.isalpha()])
        return n_dev / n_tot if n_tot else 0.0

    @classmethod
    def _chunks(cls, ln):
        if len(ln) <= cls.MAX_LEN:
            yield ln
            return
        pieces = re.split(r"(?<=[à¥¤.!?])\s+", ln)
        for piece in pieces:
            if len(piece) <= cls.MAX_LEN:
                yield piece
                continue
            words = piece.split()
            cur = ""
            for w in words:
                if len(cur) + len(w) + 1 <= cls.MAX_LEN:
                    cur = (cur + " " + w).strip()
                else:
                    if cur:
                        yield cur
                    cur = w
            if cur:
                yield cur

    def correct_text(self, text, scores=None):
        lines = text.splitlines()
        prompts, idxs = [], []
        for i, ln in enumerate(lines):
            if not DEV.search(ln):
                continue
            ln = ln.strip()
            if not ln:
                continue
            if scores is not None and i < len(scores) and scores[i] >= self.gate:
                continue
            if self._dev_ratio(ln) < self.MIN_DEV:
                continue
            for chunk in self._chunks(ln):
                prompts.append(f"correct OCR: {chunk}")
                idxs.append(i)
        if not prompts:
            return text
        from rapidfuzz.distance import Levenshtein

        fixed = list(lines)
        acc = {}
        for i, src, out in zip(idxs, prompts, self._gen(prompts)):
            src = src.removeprefix("correct OCR: ")
            d = Levenshtein.distance(src, out) / max(len(src), 1)
            if d <= self.MAX_DIV:
                acc[i] = acc.get(i, "") + (" " if acc.get(i) else "") + out
        for i, out in acc.items():
            fixed[i] = out
        return "\n".join(fixed)

    def _gen(self, prompts):
        res = []
        for s in range(0, len(prompts), self.batch):
            chunk = prompts[s:s + self.batch]
            enc = self.tok(chunk, return_tensors="pt", padding=True,
                           truncation=True, max_length=256)
            enc = {k: v.to(self.dev) for k, v in enc.items()}
            with torch.no_grad():
                gen = self.model.generate(
                    **enc,
                    max_new_tokens=self.max_new,
                    repetition_penalty=self.rep_pen,
                    no_repeat_ngram_size=self.no_rep,
                )
            res += self.tok.batch_decode(gen, skip_special_tokens=True)
        return res


class Pipe:
    # progress(page,total,stage,pct,text) - stages: render/ocr/fixer/mt5/done/complete
    def __init__(self, device="cuda", dict_path=None, model_dir=None,
                 use_fixer=True, use_mt5=True, gate=None, batch=16, max_new=128):
        self.paddle = Paddle()
        self.fixer = Fixer(dict_path) if (use_fixer and dict_path) else None
        self.mt5 = (Corr(model_dir, device=device, batch=batch, max_new=max_new,
                         gate=config.GATE if gate is None else gate)
                    if (use_mt5 and model_dir and Path(model_dir).exists()) else None)

    def convert(self, src, progress=None):
        src = Path(src)
        t0 = time.perf_counter()

        def emit(page, total, stage, pct, text=""):
            if progress:
                progress(page, total, stage, pct, text)

        pngs = render_pages(src, config.RUN / "tmp" / "pages")
        total = len(pngs)
        emit(0, total, "render", 5, "")
        emit(0, total, "ocr", 10, "")
        lm, sm = self.paddle.run(pngs)

        transcript, pages, imgs = [], [], []
        for n, png in enumerate(pngs, start=1):
            raw = "\n".join(lm[n - 1])
            # pct monotonic per page, ui bar depends on it
            emit(n, total, "fixer", (n - 1 + 0.3) / total * 100, raw)
            if self.fixer:
                raw = self.fixer.fix_text(raw)
            emit(n, total, "mt5", (n - 1 + 0.6) / total * 100, raw)
            if self.mt5:
                raw = self.mt5.correct_text(raw, sm[n - 1] or None)
            pages.append(raw)
            transcript.append(raw)
            imgs.append(png)
            emit(n, total, "done", n / total * 100, raw)

        emit(total, total, "complete", 100, "")
        return {
            "elapsed_s": time.perf_counter() - t0,
            "pages": pages,
            "transcript": "\n\n".join(transcript),
            "page_images": imgs,
        }
