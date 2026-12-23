"""The one scoring rule. It checks a resume against each requirement and adds up the points.

No AI model writes or changes a score. Every requirement that counts as met or partly met carries
the exact place in the resume that shows it, and the points in the list add up to the score.
"""

import re
from typing import Literal

from pydantic import BaseModel, Field

from app.core.degrees import degree_ranks
from app.core.experience_extractor import calculate_total_experience_years
from app.core.jd_requirements import EDUCATION_NAMES, YEARS, JobRequirements
from app.core.models import ResumeParseResult
from app.core.passages import Passage, quote_around, units
from app.core.retrieval import ResumeSearch
from app.core.taxonomy import SkillTaxonomy

Kind = Literal["must_have", "nice_to_have", "experience", "education"]
Status = Literal["met", "partly", "not_found", "unclear"]
Label = Literal["Strong", "Partial", "Limited evidence", "Needs review"]

# Share of the score for each group. Groups the job does not use are left out of the total.
# shortcut: set by judgement, tune against labelled pairs in checkpoint 10.
GROUP_WEIGHTS: dict[Kind, float] = {
    "must_have": 0.60,
    "nice_to_have": 0.10,
    "experience": 0.20,
    "education": 0.10,
}
STRONG_SCORE = 75.0
PARTIAL_SCORE = 40.0
MIN_PARSE_CONFIDENCE = 0.50
RELATED_SIMILARITY = 0.50

NEGATED = re.compile(
    r"\b(?:no|not|never|without|lacks?|lacking|unfamiliar)\b[^.;\n]{0,40}$", re.IGNORECASE
)
DATE_RANGE = re.compile(
    r"\b(?:19|20)\d\d\b.{0,15}?(?:-|–|—|\bto\b).{0,15}?(?:\b(?:19|20)\d\d\b|present|current|now|date)",
    re.IGNORECASE,
)


class Evidence(BaseModel):
    """An exact place in the saved resume text."""

    passage_id: str
    section: str
    quote: str
    start: int
    end: int


class RequirementResult(BaseModel):
    kind: Kind
    name: str
    status: Status
    detail: str
    credit: float = Field(ge=0, le=1)
    weight: float = 1.0
    points: float = 0.0
    max_points: float = 0.0
    evidence: list[Evidence] = Field(default_factory=list)


class Screening(BaseModel):
    score: float  # 0 to 100, the sum of the points
    label: Label
    reason: str
    requirements: list[RequirementResult]
    years: float | None = None


class _Resume:
    """A parsed resume with everything needed to look for evidence in it."""

    def __init__(self, parsed: ResumeParseResult, passages: list[Passage], search: ResumeSearch):
        self.text = parsed.raw_text
        self.passages = passages
        self.search = search
        self.years, _ = calculate_total_experience_years(
            parsed.experiences, raw_text=parsed.sections.get("experience", "") or self.text
        )
        self.taxonomy = SkillTaxonomy.get_instance()
        self.skills: dict[str, list[tuple[int, int]]] = {}
        for item in self.taxonomy.extract_skills_from_text(self.text):
            spans = [s for s in item["spans"] if self._usable(*s)]
            if spans:
                self.skills[item["skill"].lower()] = spans

    def _passage_at(self, start: int) -> Passage | None:
        return next((p for p in self.passages if p.start <= start < p.end), None)

    def _usable(self, start: int, end: int) -> bool:
        """Not in the contact lines, and not "no experience with ..."."""
        line = self.text[max(0, start - 80) : start]
        return self._passage_at(start) is not None and not NEGATED.search(line)

    def evidence(self, spans: list[tuple[int, int]], limit: int = 3) -> list[Evidence]:
        """Quotes for these places. Work history comes before a plain skills list."""
        found: dict[tuple[int, int], Evidence] = {}
        for start, end in spans:
            passage = self._passage_at(start)
            if passage:
                a, b = quote_around(self.text, start, end)
                found[a, b] = Evidence(
                    passage_id=passage.id,
                    section=passage.section,
                    quote=self.text[a:b],
                    start=a,
                    end=b,
                )
        in_order = sorted(found.values(), key=lambda e: (e.section == "skills", e.start))
        return in_order[:limit]

    def find_text(self, phrase: str) -> list[tuple[int, int]]:
        pattern = re.compile(rf"(?<!\w){re.escape(phrase)}(?!\w)", re.IGNORECASE)
        return [m.span() for m in pattern.finditer(self.text) if self._usable(*m.span())]


def _check_skill(kind: Kind, requirement: str, resume: _Resume) -> RequirementResult:
    """Look for a skill. "AWS or Azure" is met by either one."""
    options = [o.strip() for o in re.split(r"\s+or\s+", requirement) if o.strip()]
    names = [resume.taxonomy.canonicalize(o) or o for o in options]

    spans = [
        span
        for option, name in zip(options, names, strict=True)
        for span in (resume.skills.get(name.lower()) or resume.find_text(option))
    ]
    if evidence := resume.evidence(spans):
        only_listed = all(e.section == "skills" for e in evidence)
        detail = "Listed under skills, not shown in the work history" if only_listed else "Found"
        return RequirementResult(
            kind=kind, name=requirement, status="met", detail=detail, credit=1, evidence=evidence
        )

    wanted = {n.lower() for n in names}
    for skill, found in resume.skills.items():
        for implied, _ in resume.taxonomy.get_inferred_skills(skill):
            if implied.lower() in wanted:
                shown = resume.text[found[0][0] : found[0][1]]
                return RequirementResult(
                    kind=kind,
                    name=requirement,
                    status="partly",
                    detail=f"Not named, but {shown} normally involves {implied}",
                    credit=0.5,
                    evidence=resume.evidence(found),
                )

    # Requirements in the recruiter's own words, such as "led a sales team", are not in the skill
    # list. The closest line is offered as related, never as proof.
    if not any(resume.taxonomy.canonicalize(o) for o in options):
        line = resume.search.closest_line(requirement)
        if line and line[2] >= RELATED_SIMILARITY:
            return RequirementResult(
                kind=kind,
                name=requirement,
                status="partly",
                detail="Related text found. Please check it",
                credit=0.5,
                evidence=resume.evidence([line[:2]]),
            )
    return RequirementResult(
        kind=kind, name=requirement, status="not_found", detail="Not found in the resume", credit=0
    )


def _check_experience(wanted: float, resume: _Resume) -> RequirementResult:
    name = f"{wanted:g}+ years of experience"
    work = [p for p in resume.passages if p.section == "experience"] or resume.passages
    evidence = resume.evidence(
        [
            (p.start + m.start(), p.start + m.end())
            for pattern in (DATE_RANGE, YEARS)
            for p in work
            for m in pattern.finditer(p.text)
        ],
        limit=6,
    )
    if resume.years is None or not evidence:
        return RequirementResult(
            kind="experience",
            name=name,
            status="unclear",
            detail="The dates could not be read. Please check the resume",
            credit=0,
        )
    met = resume.years >= wanted
    return RequirementResult(
        kind="experience",
        name=name,
        status="met" if met else "partly",
        detail=f"About {resume.years:g} years found",
        credit=1 if met else resume.years / wanted,
        evidence=evidence,
    )


def _check_education(wanted: int, resume: _Resume) -> RequirementResult:
    name = "Doctorate"
    if wanted < 4:
        name = f"{EDUCATION_NAMES[wanted]}{'' if wanted == 1 else "'s"} degree or higher"
    studies = [p for p in resume.passages if p.section == "education"] or resume.passages
    best, places = 0, []
    for p in studies:
        for start, end in units(p.text, p.start):
            rank = max(degree_ranks(resume.text[start:end]), default=0)
            if rank > best:
                best, places = rank, [(start, end)]
            elif rank == best and rank > 0:
                places.append((start, end))
    if best == 0:
        return RequirementResult(
            kind="education",
            name=name,
            status="not_found",
            detail="No degree found in the resume",
            credit=0,
        )
    met, near = best >= wanted, best == wanted - 1
    return RequirementResult(
        kind="education",
        name=name,
        status="met" if met else "partly" if near else "not_found",
        detail=f"{EDUCATION_NAMES[best]} level found",
        credit=1 if met else 0.5 if near else 0,
        evidence=resume.evidence(places),
    )


def add_up(
    requirements: list[RequirementResult], group_weights: dict[Kind, float] | None = None
) -> float:
    """Share out 100 points and return the score. Fills in the points of each requirement."""
    group_weights = group_weights or GROUP_WEIGHTS
    used = {r.kind for r in requirements}
    whole = sum(group_weights.get(k, 0) for k in used)
    exact: list[float] = []
    for r in requirements:
        peers = sum(x.weight for x in requirements if x.kind == r.kind)
        share = group_weights.get(r.kind, 0) / whole if whole else 0
        exact.append(1000 * share * r.weight / peers if peers else 0.0)

    # Work in tenths of a point and hand out what rounding leaves over, largest remainder first,
    # so the parts always add up to exactly 100 and to exactly the score shown.
    tenths = [int(x) for x in exact]
    spare = round(sum(exact)) - sum(tenths)
    for i in sorted(range(len(exact)), key=lambda i: tenths[i] - exact[i])[:spare]:
        tenths[i] += 1
    for r, t in zip(requirements, tenths, strict=True):
        r.max_points = t / 10
        r.points = round(t / 10 * r.credit, 1)
    return round(sum(r.points for r in requirements), 1)


def label_for(score: float, requirements: list[RequirementResult]) -> tuple[Label, str]:
    """A label for people to act on. It never says reject: that is a person's decision."""
    if not requirements:
        return "Needs review", "This job has no requirements to check yet"
    needed = [r for r in requirements if r.kind != "nice_to_have"]
    gaps = [r.name for r in needed if r.status in ("not_found", "unclear")]
    short = [r.name for r in needed if r.kind == "experience" and r.credit < 0.8]
    if score >= STRONG_SCORE and not gaps and not short:
        partly = [r.name for r in needed if r.status == "partly"]
        if partly:
            return "Strong", f"Every required item shown, but only partly: {', '.join(partly[:4])}"
        return "Strong", "Evidence found for every required item"
    missing = gaps + [s for s in short if s not in gaps]
    reason = (
        f"Not fully shown: {', '.join(missing[:4])}"
        if missing
        else "Some items are only partly met"
    )
    if len(missing) > 4:
        reason += f" and {len(missing) - 4} more"
    return ("Partial" if score >= PARTIAL_SCORE else "Limited evidence"), reason


def screen(
    parsed: ResumeParseResult,
    job: JobRequirements,
    passages: list[Passage],
    search: ResumeSearch,
) -> Screening:
    """Check one resume against one job."""
    resume = _Resume(parsed, passages, search)
    weights = {k.lower(): v for k, v in job.skill_weights.items()}
    results = [_check_skill("must_have", s, resume) for s in job.must_have_skills]
    for r in results:
        # A requirement the recruiter gave no weight counts as an average one.
        average = sum(weights.values()) / len(weights) if weights else 1.0
        r.weight = weights.get(r.name.lower(), average) or 0.0
    results += [_check_skill("nice_to_have", s, resume) for s in job.nice_to_have_skills]
    if job.min_years_experience > 0:
        results.append(_check_experience(job.min_years_experience, resume))
    if job.min_education_rank > 0:
        results.append(_check_education(job.min_education_rank, resume))

    score = add_up(results)
    if not parsed.is_resume:
        label: Label = "Needs review"
        reason = "This file does not look like a resume"
    elif parsed.parse_confidence < MIN_PARSE_CONFIDENCE:
        label, reason = "Needs review", "The text could not be read well enough"
    else:
        label, reason = label_for(score, results)
    return Screening(
        score=score, label=label, reason=reason, requirements=results, years=resume.years
    )
