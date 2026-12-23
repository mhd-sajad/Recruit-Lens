"""Cuts a resume into passages that point at exact places in its saved text.

`resume_text[passage.start:passage.end] == passage.text` always holds, so a citation can be opened
in the original. A passage id never changes for a resume, and everything that cites one uses it.
"""

import re
from dataclasses import dataclass

from app.core.pdf_parser import section_for, split_contact_block

MAX_WORDS = 80
# A line, or a sentence inside a long line.
_UNIT = re.compile(r"[^\n]+?(?:(?<=[a-z)\d][.!?;])\s+(?=[A-Z•-])|(?=\n)|$)")


@dataclass(frozen=True)
class Passage:
    id: str
    section: str
    text: str
    start: int
    end: int


def passage_id(index: int) -> str:
    """Id of the passage stored at this position, counted from 0."""
    return f"c_{index + 1:02d}"


def units(text: str, offset: int = 0) -> list[tuple[int, int]]:
    """Start and end of each line or sentence, without surrounding spaces."""
    spans = []
    for m in _UNIT.finditer(text):
        piece = m.group()
        if piece.strip():
            start = m.start() + len(piece) - len(piece.lstrip())
            spans.append((offset + start, offset + m.start() + len(piece.rstrip())))
    return spans


def split_passages(resume_text: str) -> list[Passage]:
    """Passages of about 80 words. They never cross a section and skip the contact lines."""
    body_start = len(resume_text) - len(split_contact_block(resume_text)[1])
    groups: list[tuple[str, int, int]] = []
    section, words, fresh = "summary", 0, True
    for start, end in units(resume_text[body_start:], body_start):
        text = resume_text[start:end]
        header = section_for(text)
        if header:
            section, fresh = header, True
            continue
        count = len(text.split())
        if fresh or words + count > MAX_WORDS:
            groups.append((section, start, end))
            words, fresh = count, False
        else:
            groups[-1] = (section, groups[-1][1], end)
            words += count
    return [
        Passage(passage_id(i), section, resume_text[start:end], start, end)
        for i, (section, start, end) in enumerate(groups)
    ]


def quote_around(text: str, start: int, end: int, width: int = 200) -> tuple[int, int]:
    """Widen a match to the line or sentence it sits in, cut at word edges if that is long."""
    for unit_start, unit_end in units(text):
        if unit_start <= start < unit_end:
            break
    else:
        return start, end
    if unit_end - unit_start > width:
        left = max(unit_start, start - width // 2)
        right = min(unit_end, max(end, left + width))
        if left > unit_start:
            space = re.compile(r"\s").search(text, left, start)
            left = space.end() if space else start
        if right < unit_end:
            space_at = max(text.rfind(" ", end, right), text.rfind("\n", end, right))
            right = space_at if space_at > 0 else end
        unit_start, unit_end = left, right
    return unit_start, max(unit_end, end)
