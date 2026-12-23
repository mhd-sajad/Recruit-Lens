"""Finds degrees in text. Used for both job descriptions and resumes, so the two always agree."""

import re

# After a bare two-letter degree there must be something that makes it a degree: "BS in", "BA : Law".
_CONTEXT = r"(?=\s*(?:/|\(|:|in\b|of\b|or\b|and\b|degree|,\s*[A-Z][a-z]|[–-]\s|[A-Z][a-z]|$))"
# "MS" is also Microsoft and "MA" a US state, so these need a clearer sign.
_MASTER_CONTEXT = (
    r"(?=\s*(?:/|\(|:|[–-]\s|in\b|degree|or\s+(?:higher|above|PhD|Ph\.D)"
    r"|(?:Computer|Information|Data|Mechanical|Electrical|Civil|Engineering)\b))"
)

DEGREES: list[tuple[int, re.Pattern[str]]] = [
    (4, re.compile(r"\b(?:ph\.?\s?d|doctorate|doctoral|doctor of|ed\.d|d\.sc)\b|\bM\.D\.", re.I)),
    (
        3,
        re.compile(
            r"(?i:\bmaster['’]?s\b(?!\s+(?:the|in\s+chess))|\bmaster(?:\s+degree|\s+of\b|\s*:)"
            r"|\bm\.\s?(?:s|a|e|sc|tech|com|eng)\b|\b(?:msc|mtech|m\.tech|mba|mca|mcom|meng|pgdm)\b"
            r"|\bdipl\.?-ing\b)"
            rf"|(?<!, )\b(?:MS|MA|ME)\b{_MASTER_CONTEXT}"
        ),
    ),
    (
        2,
        re.compile(
            r"(?i:\bbachelor['’]?s?\b|\bundergraduate degree\b|\bb\.\s?(?:s|a|e|sc|tech|com|eng)\b"
            r"|\b(?:bsc|btech|beng|bca|bba|bcom|llb|mbbs)\b)"
            rf"|(?<!, )\b(?:BS|BA|BE)\b{_CONTEXT}",
            re.M,
        ),
    ),
    (
        1,
        re.compile(
            r"(?i:\bassociate['’]?s?(?:\s+(?:degree|of|in)\b|\s*:))|\bA\.\s?[SA]\.|\bAAS\b|\bA[AS]\s*(?::|degree\b)"
        ),
    ),
    (
        0,
        re.compile(
            r"\b(?:high school|ged|secondary school|higher secondary|matriculation|10\+2)\b", re.I
        ),
    ),
]


def degree_ranks(text: str) -> list[int]:
    """Every degree level mentioned: 4 doctorate, 3 master's, 2 bachelor's, 1 associate, 0 school."""
    return [rank for rank, pattern in DEGREES if pattern.search(text)]
