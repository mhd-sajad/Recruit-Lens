"""Reads a job description into requirements with fixed rules.

The result is a starting point: the recruiter can change it, and what they save is what gets scored.
A must-have can offer a choice, written as "AWS or Azure"; having any one of them is enough.
"""

import re

from pydantic import BaseModel, Field

from app.core.degrees import degree_ranks
from app.core.taxonomy import SkillTaxonomy

MUST_HAVE_HEADERS = (
    "requirements",
    "required",
    "basic qualifications",
    "minimum qualifications",
    "key qualifications",
    "job requirements",
    "what you'll need",
    "what you need",
    "what we're looking for",
    "what we are looking for",
    "must have",
    "must-have",
    "who you are",
    "about you",
    "skills",
    "key skills",
    "technical skills",
    "qualifications",
    "your profile",
)
NICE_TO_HAVE_HEADERS = (
    "preferred",
    "bonus",
    "nice to have",
    "nice-to-have",
    "good to have",
    "good-to-have",
    "what will set you apart",
    "what sets you apart",
    "desired",
    "desirable",
    "additional qualifications",
)
# These end a requirements list, so what follows is not read as a requirement.
OTHER_HEADERS = (
    "about us",
    "about the",
    "about our",
    "who we are",
    "our company",
    "company",
    "responsibilities",
    "key responsibilities",
    "what you'll do",
    "what you will do",
    "your role",
    "the role",
    "role overview",
    "job description",
    "duties",
    "day to day",
    "benefits",
    "perks",
    "what we offer",
    "we offer",
    "why join",
    "compensation",
    "salary",
    "how to apply",
    "equal opportunity",
    "our tech stack",
    "location",
)

NICE_CUES = re.compile(
    r"\bpreferr(?:ed|ably)\b|\ba (?:big |strong |huge )?plus\b|\bplus$|\bbonus\b|\bideally\b"
    r"|\b(?:nice|good|great)[\s-]to[\s-]have\b|\ban? (?:added )?advantage\b|\bdesir(?:able|ed)\b"
    r"|\boptional\b|\bbeneficial\b",
    re.I,
)
MUST_CUES = re.compile(
    r"\brequire[sd]?\b|\bmust\b|\bessential\b|\bminimum\b|\bmandatory\b|\bat least\b|\bneeds? to\b",
    re.I,
)
NOT_NEEDED = re.compile(
    r"\bno (?:\w+ ){0,3}(?:required|needed|necessary|degree|experience)\b"
    r"|\bnot (?:be )?(?:required|needed|necessary|mandatory)\b|\bwithout\b",
    re.I,
)

# These are nearly always in the text about applying, not in the work.
APPLYING = {"LinkedIn", "Facebook", "E-Verify", "Job posting"}

NUMBER_WORDS = {
    w: n
    for n, w in enumerate(
        "one two three four five six seven eight nine ten eleven twelve".split(), start=1
    )
} | {"fifteen": 15}
_NUM = r"(\d{1,2}|" + "|".join(NUMBER_WORDS) + ")"
YEARS = re.compile(
    rf"\b{_NUM}\s*(?:\(\d+\)\s*)?(?:\+|plus)?\s*(?:(?:-|–|—|to)\s*{_NUM}\s*\+?\s*)?(?:years?|yrs?)\b",
    re.I,
)
EXPERIENCE_WORDS = re.compile(
    r"\bexperienced?\b|\bexp\b|\bbackground\b|\bhands[\s-]on\b|\bworking (?:with|in|as)\b"
    r"|\b(?:years?|yrs?)['’]?\s+(?:of|in|as|with|building|developing|leading|managing)\b",
    re.I,
)
# "25 years of history", "18 years old", "founded 10 years ago", "we have 12 years..."
NOT_EXPERIENCE = re.compile(
    r"\bhistory\b|\bfounded\b|\bin business\b|\bago\b|\bold\b|\banniversary\b|\btrack record\b"
    r"|\bcompany\b|\bour\b|\bwe(?:['’]ve| have)\b|\bcontract\b|\bwarranty\b|\bheritage\b"
    r"|\b(?:past|last|next|over the)\s+\w+\s+(?:years|yrs)\b",
    re.I,
)

EDUCATION_NAMES = {1: "Associate", 2: "Bachelor", 3: "Master", 4: "Doctorate"}


class JobRequirements(BaseModel):
    """What a job asks for."""

    job_id: str | None = None
    title: str | None = None
    min_years_experience: float = Field(default=0.0, ge=0, le=50)
    max_years_experience: float | None = None
    min_education_rank: int = Field(default=0, ge=0, le=4)
    min_education_name: str | None = None
    must_have_skills: list[str] = Field(default_factory=list)
    nice_to_have_skills: list[str] = Field(default_factory=list)
    skill_weights: dict[str, float] = Field(default_factory=dict)
    edited_by_recruiter: bool = False


def _header_kind(line: str) -> str | None:
    text = line.strip().lstrip("#*•- ").rstrip(":* ").lower().replace("’", "'")
    if not text or len(text) > 45 or (len(text.split()) > 5 and not line.rstrip().endswith(":")):
        return None
    if line.lstrip()[:1] in "-•*" and not line.rstrip().endswith((":", "*")):
        return None  # a bullet in a list, not a header
    for kind, headers in (
        ("nice_to_have", NICE_TO_HAVE_HEADERS),
        ("general", OTHER_HEADERS),
        ("must_have", MUST_HAVE_HEADERS),
    ):
        if any(text == h or text.startswith(h + " ") for h in headers):
            return kind
    return None


def segment_jd_sections(jd_text: str) -> dict[str, str]:
    """Split a job description into must_have, nice_to_have and general text."""
    sections: dict[str, list[str]] = {}
    current = "general"
    for line in jd_text.split("\n"):
        if not line.strip():
            continue
        kind = _header_kind(line)
        if kind:
            current = kind
        else:
            sections.setdefault(current, []).append(line.strip())
    return {k: "\n".join(v) for k, v in sections.items()}


def _sentences(text: str) -> list[str]:
    return [s for s in re.split(r"[\n;]|(?<=[a-z)\d])[.!]\s+(?=[A-Z])", text) if s.strip()]


def _required_parts(text: str) -> list[str]:
    """Sentences that state a requirement, leaving out the optional and the not-needed."""
    parts: list[str] = []
    for sentence in _sentences(text):
        if NICE_CUES.search(sentence) and MUST_CUES.search(sentence):
            # "Bachelor's required, Master's preferred": judge each side of the comma alone.
            pieces = sentence.split(",")
        else:
            pieces = [sentence]
        parts += [p for p in pieces if not NICE_CUES.search(p) and not NOT_NEEDED.search(p)]
    return parts


def extract_years_of_experience(text: str) -> tuple[float, float | None]:
    """The highest minimum asked for, and its upper end if the text gives a range."""
    best: tuple[float, float | None] = (0.0, None)
    for part in _required_parts(text):
        if NOT_EXPERIENCE.search(part):
            continue
        for m in YEARS.finditer(part):
            if not (EXPERIENCE_WORDS.search(part) or MUST_CUES.search(part)):
                continue
            low, high = (
                float(NUMBER_WORDS.get(g.lower(), 0) or g) if g else None for g in m.groups()
            )
            if low and low <= 20 and low > best[0]:
                best = (low, high)
    return best


def extract_education_requirement(text: str) -> tuple[int, str | None]:
    """The lowest degree that satisfies the text: "Bachelor's or Master's" asks for a Bachelor's."""
    ranks = [min(r) for p in _required_parts(text) if (r := [x for x in degree_ranks(p) if x > 0])]
    rank = max(ranks, default=0)
    return rank, EDUCATION_NAMES.get(rank)


def _skills_in(line: str, taxonomy: SkillTaxonomy) -> list[str]:
    """Skills in reading order, with alternatives joined: "AWS, Azure or GCP" is one entry."""
    found = sorted(
        (start, end, item["skill"])
        for item in taxonomy.extract_skills_from_text(line)
        for start, end in item["spans"]
        if item["skill"] not in APPLYING
    )
    # Drop a match that sits inside a longer one ("SQL" in "SQL Server").
    spans: list[tuple[int, int, str]] = []
    for start, end, skill in found:
        if spans and start < spans[-1][1]:
            if end - start > spans[-1][1] - spans[-1][0]:
                spans[-1] = (start, end, skill)
            continue
        spans.append((start, end, skill))

    groups: list[list[str]] = []
    joins: list[str] = []
    for i, (start, _, skill) in enumerate(spans):
        between = line[spans[i - 1][1] : start].strip().lower() if i else None
        if between in {",", "/", "or", ", or"}:
            groups[-1].append(skill)
            joins[-1] += f" {between}"
        else:
            groups.append([skill])
            joins.append("")
    skills: list[str] = []
    for group, join in zip(groups, joins, strict=True):
        names = list(dict.fromkeys(group))
        skills += [" or ".join(names)] if re.search(r"\bor\b", join) else names
    return skills


def extract_job_requirements(
    jd_text: str,
    job_id: str | None = None,
    title: str | None = None,
    taxonomy: SkillTaxonomy | None = None,
) -> JobRequirements:
    """Read a job description into requirements."""
    taxonomy = taxonomy or SkillTaxonomy.get_instance()
    sections = segment_jd_sections(jd_text)
    must: dict[str, None] = {}
    nice: dict[str, None] = {}

    for section, text in sections.items():
        for sentence in _sentences(text):
            if NOT_NEEDED.search(sentence):
                continue
            skills = dict.fromkeys(_skills_in(sentence, taxonomy))
            if section == "nice_to_have" or NICE_CUES.search(sentence):
                nice.update(skills)
            elif (
                section == "must_have" or MUST_CUES.search(sentence) or "must_have" not in sections
            ):
                must.update(skills)
            # Otherwise it describes the company or the work, not what the person must have.

    asked = "\n".join(t for s, t in sections.items() if s != "nice_to_have")
    min_years, max_years = extract_years_of_experience(asked)
    rank, name = extract_education_requirement(asked)
    return JobRequirements(
        job_id=job_id,
        title=title,
        min_years_experience=min_years,
        max_years_experience=max_years,
        min_education_rank=rank,
        min_education_name=name,
        must_have_skills=list(must),
        nice_to_have_skills=[s for s in nice if s not in must],
    )
