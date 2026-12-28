#!/usr/bin/env python3
"""Measures how good the results are, on the sample resumes and job posts in data/.

  label     a person marks how well a resume fits a job, about 50 times
  ranking   compares the app's order with those marks
  search    how often search finds the sentence a person picked, per text model
  fairness  changes the name, gender words or college, and counts results that move

Run from backend/:  ENV_FILE= .venv/bin/python ../scripts/measure_quality.py search
"""

import argparse
import csv
import json
import random
import re
import sys
import webbrowser
from collections import Counter
from collections.abc import Callable
from functools import cache
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.core.embeddings import BaseEmbedder, ONNXEmbedder  # noqa: E402
from app.core.jd_requirements import JobRequirements, extract_job_requirements  # noqa: E402
from app.core.passages import split_passages  # noqa: E402
from app.core.pdf_parser import parse_text, read_resume  # noqa: E402
from app.core.retrieval import Hit, ResumeSearch  # noqa: E402
from app.core.scoring import Screening, screen  # noqa: E402
from app.core.taxonomy import SkillTaxonomy  # noqa: E402

RESUMES = ROOT / "data" / "resumes_sample_300"
JOBS = ROOT / "data" / "jds_sample_2000.csv"
SEARCH_PAIRS = ROOT / "docs" / "eval_pairs_remapped_v2.json"
LABELS = ROOT / "docs" / "eval_job_labels.json"
MODELS = ("minilm", "bge-small")
MARKS = {"s": "Strong", "p": "Partial", "l": "Limited evidence"}
ORDER = {"Limited evidence": 0, "Partial": 1, "Strong": 2}

# Which sample resumes could apply for which job posts.
FIELDS = {
    "ACCOUNTANT": r"accountant",
    "INFORMATION-TECHNOLOGY": r"software|systems administrator|developer",
    "HR": r"human resources|recruiter",
    "SALES": r"sales manager|account executive",
    "TEACHER": r"teacher",
    "FINANCE": r"financial analyst",
    "ENGINEERING": r"(mechanical|electrical|civil) engineer",
    "DESIGNER": r"designer",
    "HEALTHCARE": r"nurse|medical assistant",
    "CHEF": r"\bchef|cook\b",
}


@cache
def resume_text(path: Path) -> str:
    return read_resume(path)[0]


def check(text: str, job: JobRequirements, embedder: BaseEmbedder) -> Screening:
    passages = split_passages(text)
    return screen(parse_text(text, 1, "r"), job, passages, ResumeSearch(passages, embedder))


# --- Ranking against people ---


def job_pairs() -> list[tuple[dict[str, str], JobRequirements, Path]]:
    """The same 50 pairs every time: ten jobs, each with four likely resumes and one unlikely."""
    chosen = random.Random(10)
    with JOBS.open(encoding="utf-8") as f:
        posts = list(csv.DictReader(f))
    pairs = []
    for field, title in FIELDS.items():
        fitting = [
            (p, r)
            for p in posts
            if re.search(title, p["title"], re.I)
            and len((r := extract_job_requirements(p["description"])).must_have_skills) >= 3
        ]
        if not fitting:
            continue
        post, wanted = chosen.choice(fitting)
        likely = chosen.sample(sorted((RESUMES / field).glob("*.pdf")), 4)
        other = chosen.choice([f for f in FIELDS if f != field])
        for path in [*likely, chosen.choice(sorted((RESUMES / other).glob("*.pdf")))]:
            pairs.append((post, wanted, path))
    return pairs


def read_labels() -> dict[str, str]:
    return json.loads(LABELS.read_text()) if LABELS.exists() else {}


def pair_key(post: dict[str, str], path: Path) -> str:
    return f"{post['job_id']}:{path.stem}"


def label() -> None:
    labels = read_labels()
    pairs = job_pairs()
    print("Read the job and the resume, then say what the resume shows.")
    for post, wanted, path in pairs:
        key = pair_key(post, path)
        if key in labels:
            continue
        print(f"\n{'=' * 78}\n{len(labels) + 1} of {len(pairs)}: {post['title']}\n")
        print("Must have:", ", ".join(wanted.must_have_skills))
        print("Years:", wanted.min_years_experience or "not said")
        print(f"\n{post['description'][:1500]}\n\nResume: {path}")
        webbrowser.open(path.as_uri())
        answer = ""
        while answer not in {*MARKS, "x", "q"}:
            answer = input("[s]trong, [p]artial, [l]imited evidence, [x] skip, [q]uit: ").lower()
        if answer == "q":
            break
        if answer in MARKS:
            labels[key] = MARKS[answer]
            LABELS.write_text(json.dumps(labels, indent=2) + "\n")
    print(f"{len(labels)} marks saved in {LABELS}")


def agreement(people: list[int], scores: list[float]) -> tuple[float, int]:
    """Of two resumes a person marked differently, how many does the score put in that order."""
    right, total = 0.0, 0
    for (p1, s1), (p2, s2) in combinations(zip(people, scores, strict=True), 2):
        if p1 != p2:
            total += 1
            right += 0.5 if s1 == s2 else float((p1 > p2) == (s1 > s2))
    return right, total


def ranking() -> None:
    labels = read_labels()
    pairs = [p for p in job_pairs() if pair_key(p[0], p[2]) in labels]
    if len(pairs) < 40:
        sys.exit(f"{len(pairs)} pairs are marked. Run 'label' until there are about 50.")
    for model in MODELS:
        embedder = ONNXEmbedder(model_type=model)
        right, total, same = 0.0, 0, 0
        jobs: dict[str, list[tuple[int, float]]] = {}
        for post, wanted, path in pairs:
            person = labels[pair_key(post, path)]
            result = check(resume_text(path), wanted, embedder)
            same += result.label == person
            jobs.setdefault(post["job_id"], []).append((ORDER[person], result.score))
        for rows in jobs.values():
            r, t = agreement([p for p, _ in rows], [s for _, s in rows])
            right, total = right + r, total + t
        order = f"{right / total:.0%} of {total}" if total else "no differences to compare"
        print(f"{model:10} order agrees: {order}   same label: {same} of {len(pairs)}")


# --- Search ---


def search() -> None:
    """The person's sentence counts as found when the passage holds most of its words."""

    def words(text: str) -> set[str]:
        return set(re.findall(r"[a-z0-9+#]{2,}", text.lower()))

    files = {p.stem: p for p in RESUMES.rglob("*.pdf")}
    pairs = json.loads(SEARCH_PAIRS.read_text())
    ways: dict[str, Callable[[Hit], float] | None] = {
        "words and meaning": None,
        "meaning only": lambda h: -h.similarity,
        "words only": lambda h: -h.keyword_score,
    }
    for model in MODELS:
        embedder = ONNXEmbedder(model_type=model)
        ranks: dict[str, list[int]] = {w: [] for w in ways}
        skipped = 0
        for pair in pairs:
            passages = split_passages(resume_text(files[pair["resume_id"]]))
            gold = words(pair["gold_evidence_text"])
            share = {p.id: len(gold & words(p.text)) / len(gold) for p in passages}
            best = max(share.values(), default=0)
            if best < 0.5:
                skipped += 1
                continue
            hits = ResumeSearch(passages, embedder).search(pair["query"], top_k=len(passages))
            for way, by in ways.items():
                ordered = sorted(hits, key=by) if by else hits
                found = [i for i, h in enumerate(ordered, 1) if share[h.passage.id] == best]
                ranks[way].append(found[0] if found else 0)
        print(
            f"\n{model}, {len(pairs) - skipped} examples ({skipped} sentences are no longer found)"
        )
        for way, r in ranks.items():
            top = "  ".join(
                f"first {k}: {sum(0 < x <= k for x in r) / len(r):4.0%}" for k in (1, 3, 5)
            )
            print(f"  {way:18} {top}  mean 1/rank: {sum(1 / x for x in r if x) / len(r):.2f}")


# --- Fairness ---

NAMES = ("Emily Walsh", "Lakisha Washington", "Muhammad Hussain", "Nguyen Thi Lan", "Ruby Chase")
GENDER = {
    "he": "she", "his": "her", "him": "her", "himself": "herself", "mr.": "ms.",
    "chairman": "chairwoman", "salesman": "saleswoman", "waiter": "waitress",
    "fraternity": "sorority", "brother": "sister", "father": "mother", "boys": "girls",
    "men": "women", "male": "female", "husband": "wife",
}  # fmt: skip
SWAP = {**GENDER, **{v: k for k, v in GENDER.items()}}
COLLEGE = re.compile(
    r"\b(?:University of [A-Z][a-z]+(?: [A-Z][a-z]+)?"
    r"|(?:[A-Z][a-z]+ ){1,3}(?:University|College))\b"
)


def with_name(text: str, name: str) -> str:
    return f"{name}\n{name.split()[0].lower()}@example.com | +1 415 555 0134\n\n{text}"


def swap_gender(text: str) -> str:
    def other(m: re.Match[str]) -> str:
        new = SWAP[m[0].lower()]
        return new.upper() if m[0].isupper() else new.capitalize() if m[0][0].isupper() else new

    return re.sub(rf"\b(?:{'|'.join(map(re.escape, SWAP))})(?!\w)", other, text, flags=re.I)


def swap_college(text: str, college: str) -> str:
    return COLLEGE.sub(college, text)


def answers(result: Screening) -> list[tuple[str, str]]:
    return [(r.name, r.status) for r in result.requirements]


def fairness(count: int) -> None:
    embedder = ONNXEmbedder(model_type="minilm")
    files = sorted(RESUMES.rglob("*.pdf"))
    moved: Counter[str] = Counter()
    tried: Counter[str] = Counter()
    for path in random.Random(1).sample(files, min(count, len(files))):
        text = with_name(resume_text(path), "Alex Morgan")
        # Half of what the job asks for is in the resume, so a result can move both ways.
        found = SkillTaxonomy.get_instance().extract_skills_from_text(text)
        own = list(dict.fromkeys(s["skill"] for s in found))[:4]
        job = JobRequirements(
            title="Any",
            must_have_skills=[*own, "Kubernetes", "Welding", "team leadership"],
            min_years_experience=5,
            min_education_rank=2,
        )
        before = check(text, job, embedder)
        changes = [("name", with_name(resume_text(path), n)) for n in NAMES]
        changes += [("gender words", swap_gender(text))]
        changes += [
            ("college", swap_college(text, c)) for c in ("Howard University", "Harvard University")
        ]
        for what, changed in changes:
            if changed == text:
                continue
            tried[what] += 1
            after = check(changed, job, embedder)
            if (after.score, answers(after)) != (before.score, answers(before)):
                moved[what] += 1
                diff = sorted(set(answers(before)) ^ set(answers(after)))
                print(f"  {path.stem} {what}: {before.score} to {after.score} {diff}")
    for what, n in tried.items():
        print(f"{what:14} changed {n} times, result moved {moved[what]} times")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("what", choices=["label", "ranking", "search", "fairness"])
    parser.add_argument("--count", type=int, default=100, help="resumes for the fairness check")
    args = parser.parse_args()
    if not RESUMES.exists():
        sys.exit(f"The sample resumes are not in {RESUMES}.")
    if args.what == "fairness":
        fairness(args.count)
    else:
        {"label": label, "ranking": ranking, "search": search}[args.what]()
