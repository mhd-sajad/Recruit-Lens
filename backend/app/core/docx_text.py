"""Reads the text of a Word file with the standard library: a .docx is a zip of XML files."""

import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
FALLBACK = "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"
MAX_XML_BYTES = 20 * 1024 * 1024
PARTS = re.compile(r"word/(header\d*|document|footer\d*)\.xml")


def _walk(node: ElementTree.Element, out: list[str]) -> None:
    if node.tag == W + "t":
        out.append(node.text or "")
    elif node.tag == W + "tab":
        out.append("\t")
    elif node.tag in (W + "br", W + "cr"):
        out.append("\n")
    # Word stores each text box twice, once as a fallback for old versions.
    elif node.tag != FALLBACK:
        for child in node:
            _walk(child, out)
        if node.tag == W + "p":
            out.append("\n")


def extract_docx_text(path: Path) -> str:
    """Text of the headers, then the body with its tables and text boxes, then the footers."""
    order = {"h": 0, "d": 1, "f": 2}
    texts: dict[str, None] = {}  # first-page and other headers often repeat each other
    with zipfile.ZipFile(path) as docx:
        parts = [i for i in docx.infolist() if PARTS.fullmatch(i.filename)]
        if sum(p.file_size for p in parts) > MAX_XML_BYTES:
            raise ValueError("The Word file is too large to read")
        for part in sorted(parts, key=lambda p: (order[p.filename[5]], p.filename)):
            out: list[str] = []
            _walk(ElementTree.fromstring(docx.read(part)), out)
            texts["".join(out).strip()] = None
    return "\n".join(t for t in texts if t)
