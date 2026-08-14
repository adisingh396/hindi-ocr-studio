# docling pulled heron layout model which needs transformers 5.x, that broke
# the mt5 corrector (4.48.x). so render pdfs ourselves and feed pages like images.
import fitz
from pathlib import Path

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
