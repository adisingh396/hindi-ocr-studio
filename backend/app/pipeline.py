# quick try with docling, it handles pdf + images out of the box
from docling.document_converter import DocumentConverter


def convert(src):
    conv = DocumentConverter()
    res = conv.convert(src)
    return res.document.export_to_markdown()
