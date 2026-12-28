"""Search inside one resume, the scoring rule, and the service that saves results."""

import hashlib
import re
from datetime import UTC, datetime
from typing import Any

import numpy as np
import pytest
from httpx import AsyncClient, Response
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.auth.security import create_access_token
from app.config import settings
from app.core.embeddings import BaseEmbedder
from app.core.jd_requirements import JobRequirements
from app.core.passages import split_passages
from app.core.pdf_parser import parse_text
from app.core.retrieval import ResumeSearch
from app.core.scoring import Screening, add_up, label_for, screen
from app.core.screening import get_embedder
from app.db.models import BackgroundTask, Evaluation, Job, Resume, User
from app.db.session import AsyncSessionLocal
from app.worker.tasks import process_batch_ingestion

RESUME = """Maria Lopez
maria.lopez@example.com | +1 415 555 0134

SUMMARY
Backend engineer who builds payment systems and likes simple tools.

EXPERIENCE
Senior Software Engineer at Brightpay (Jan 2018 - Dec 2024)
- Built payment services in Python and FastAPI, used by 40 banks.
- Moved the PostgreSQL database to new servers without downtime.
- No experience with Kubernetes, the platform team ran it.

EDUCATION
Bachelor of Science in Computer Science, State University, 2017

SKILLS
Python, FastAPI, PostgreSQL, Docker, Git
"""
JOB = JobRequirements(
    title="Backend Engineer",
    must_have_skills=["Python", "PostgreSQL"],
    nice_to_have_skills=["Docker"],
    min_years_experience=5,
    min_education_rank=2,
)


class WordEmbedder(BaseEmbedder):
    """Texts that share words are close. Enough to test the logic without the real model."""

    dimension = 256
    model_name = "words"

    def embed_texts(self, texts: list[str], batch_size: int = 32) -> np.ndarray:
        out = np.zeros((len(texts), 256), dtype=np.float32)
        for i, t in enumerate(texts):
            for w in re.findall(r"[a-z]{3,}", t.lower()):
                out[i, int(hashlib.md5(w.encode()).hexdigest(), 16) % 256] += 1
        return out / np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-9)

    def embed_query(self, query: str) -> np.ndarray:
        return np.asarray(self.embed_texts([query])[0])


def check(text: str, job: JobRequirements = JOB, embedder: BaseEmbedder | None = None) -> Screening:
    passages = split_passages(text)
    search = ResumeSearch(passages, embedder or WordEmbedder())
    return screen(parse_text(text, 1, "r"), job, passages, search)


def status_of(result: Screening) -> dict[str, str]:
    return {r.name: r.status for r in result.requirements}


# --- Passages and search ---


def test_passages_are_exact_places_and_leave_out_contact_details() -> None:
    passages = split_passages(RESUME)
    assert [p.id for p in passages[:2]] == ["c_01", "c_02"]
    assert all(RESUME[p.start : p.end] == p.text for p in passages)
    assert not any("maria" in p.text.lower() for p in passages)


def test_search_stays_inside_one_resume_and_can_find_nothing() -> None:
    other = "EXPERIENCE\nCardiologist treating children with rare heart conditions since 2010.\n"
    search = ResumeSearch(split_passages(RESUME), WordEmbedder())
    assert "Python and FastAPI" in search.search("payment services", top_k=1)[0].passage.text
    assert search.search("cardiologist treating children") == []
    found = ResumeSearch(split_passages(other), WordEmbedder()).search("cardiologist")
    assert all(other[h.passage.start : h.passage.end] == h.passage.text for h in found)


# --- The scoring rule ---


def test_every_met_item_has_an_exact_quote_and_points_add_up() -> None:
    result = check(RESUME)
    assert result.label == "Strong"
    assert set(status_of(result).values()) == {"met"}
    for r in result.requirements:
        assert r.evidence
        assert all(RESUME[e.start : e.end] == e.quote for e in r.evidence)
    assert result.score == round(sum(r.points for r in result.requirements), 1) == 100
    assert round(sum(r.max_points for r in result.requirements), 1) == 100


def test_strong_cannot_miss_a_must_have() -> None:
    job = JOB.model_copy(
        update={"must_have_skills": ["Python", "PostgreSQL", "FastAPI", "Git", "Kubernetes"]}
    )
    result = check(RESUME, job)
    # "No experience with Kubernetes" is not evidence of it.
    assert status_of(result)["Kubernetes"] == "not_found"
    assert result.score >= 75
    assert result.label == "Partial"
    assert "Kubernetes" in result.reason


def test_no_result_ever_says_reject() -> None:
    assert check("EXPERIENCE\nBaker at Corner Bakery (2019 - 2021)\n").label in (
        "Limited evidence",
        "Needs review",
    )


def test_either_option_is_enough_and_related_text_is_only_partly_met() -> None:
    job = JobRequirements(
        title="x",
        must_have_skills=["Java or Python", "moved databases without downtime", "nursing"],
    )
    result = status_of(check(RESUME, job, get_embedder()))
    assert result["Java or Python"] == "met"
    assert result["moved databases without downtime"] == "partly"
    assert result["nursing"] == "not_found"


def test_unreadable_dates_are_unclear_not_zero_years() -> None:
    result = check(re.sub(r"\(Jan 2018 - Dec 2024\)|, 2017", "", RESUME))
    assert status_of(result)["5+ years of experience"] == "unclear"
    assert result.label != "Strong"


def test_same_result_for_other_people_and_no_gain_from_repeating() -> None:
    base = check(RESUME)
    renamed = check(RESUME.replace("Maria Lopez", "Ahmed Khan").replace("maria.lopez", "a.khan"))
    stuffed = check(RESUME + "Python " * 60)
    without = check(RESUME.replace("PostgreSQL", "files"))
    assert renamed.score == stuffed.score == base.score
    assert without.score < base.score


def test_what_if_without_changes_gives_the_same_score() -> None:
    job = JOB.model_copy(
        update={
            "must_have_skills": ["Python", "Kubernetes", "Git"],
            "skill_weights": {"Python": 0.5, "Kubernetes": 0.3},
        }
    )
    result = check(RESUME, job)
    again = Screening.model_validate(result.model_dump())
    assert add_up(again.requirements) == result.score
    assert label_for(result.score, again.requirements)[0] == result.label


# --- Saving results ---


async def _make_job(*texts: str) -> tuple[str, str, list[str]]:
    async with AsyncSessionLocal() as db:
        user = User(email="s@example.com", hashed_password="x", full_name="S", role="recruiter")
        db.add(user)
        await db.flush()
        job = Job(
            user_id=user.id,
            title=JOB.title,
            raw_text="text",
            requirements_json=JOB.model_dump(),
            weights_json={},
        )
        db.add(job)
        await db.flush()
        resumes = [
            Resume(
                user_id=user.id,
                job_id=job.id,
                filename=f"{i}.pdf",
                storage_path=f"missing/{i}.pdf",
                file_hash=str(i),
                status="pending",
                raw_text=text,
                parse_result_json={"page_count": 1},
            )
            for i, text in enumerate(texts)
        ]
        db.add_all(resumes)
        await db.commit()
        return user.id, job.id, [r.id for r in resumes]


async def _run(user_id: str, job_id: str) -> BackgroundTask:
    async with AsyncSessionLocal() as db:
        task = BackgroundTask(
            user_id=user_id,
            task_type="batch_ingestion",
            status="pending",
            payload_json={"job_id": job_id},
            result_json={},
        )
        db.add(task)
        await db.commit()
        task_id = task.id
    await process_batch_ingestion(task_id)
    async with AsyncSessionLocal() as db:
        done = await db.get(BackgroundTask, task_id)
        assert done
        return done


async def _evaluation(resume_id: str) -> Evaluation:
    async with AsyncSessionLocal() as db:
        found = await db.scalar(
            select(Evaluation)
            .options(selectinload(Evaluation.emails))
            .where(Evaluation.resume_id == resume_id)
        )
        assert found
        return found


@pytest.mark.asyncio
async def test_batch_saves_once_and_a_changed_job_updates_the_score_only(clean_db: None) -> None:
    # The second resume has no saved text and no file, so it fails without stopping the others.
    user_id, job_id, (good, broken) = await _make_job(RESUME, "")
    task = await _run(user_id, job_id)
    assert (task.status, task.progress, task.result_json["failed"]) == ("completed", 2, 1)
    first = await _evaluation(good)
    assert first.tier == "Strong"
    assert first.explanation_type == "template"

    async with AsyncSessionLocal() as db:
        saved = await db.get(Evaluation, first.id)
        assert saved
        saved.stage = "shortlisted"
        await db.commit()
    await _run(user_id, job_id)
    assert (await _evaluation(good)).updated_at >= first.updated_at

    async with AsyncSessionLocal() as db:
        job = await db.get(Job, job_id)
        assert job
        job.requirements_json = {**job.requirements_json, "must_have_skills": ["Python", "Rust"]}
        await db.commit()
    await _run(user_id, job_id)
    second = await _evaluation(good)
    assert second.id == first.id
    assert second.total_score < first.total_score
    assert second.stage == "shortlisted"
    async with AsyncSessionLocal() as db:
        failed = await db.get(Resume, broken)
        assert failed and failed.status == "error"
        # A score saved by an older version, of a file that can no longer be read
        db.add(
            Evaluation(
                user_id=user_id,
                job_id=job_id,
                resume_id=broken,
                stage="shortlisted",
                total_score=93.4,
                tier="Strong",
                confidence=1,
                breakdown_json={},
                evidence_hash="old",
            )
        )
        await db.commit()
    await _run(user_id, job_id)
    unread = await _evaluation(broken)
    assert (unread.total_score, unread.tier, unread.stage) == (0, "Needs review", "shortlisted")


async def test_what_if_questions_and_ai_text_through_the_api(
    async_client: AsyncClient, clean_db: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    user_id, job_id, (resume_id,) = await _make_job(RESUME)
    await _run(user_id, job_id)
    evaluation = await _evaluation(resume_id)
    auth = {"Authorization": f"Bearer {create_access_token({'sub': user_id, 'role': 'recruiter'})}"}

    async def post(path: str, body: dict[str, Any] | None = None) -> Response:
        return await async_client.post(f"/api/v1/{path}", headers=auth, json=body or {})

    # What-if: nothing changed, one answer changed, and a name that does not exist.
    what_if = f"evaluations/{evaluation.id}/what-if"
    same = (await post(what_if)).json()
    assert same["new_score"] == same["original_score"] == evaluation.total_score
    worse = (await post(what_if, {"statuses": {"Python": "not_found"}})).json()
    assert worse["new_score"] < same["new_score"]
    assert worse["new_tier"] == "Partial"
    assert (await post(what_if, {"statuses": {"Rust": "met"}})).status_code == 400
    assert (await _evaluation(resume_id)).total_score == evaluation.total_score

    # Each citation in the answer opens the exact passage in the saved text.
    detail = (await async_client.get(f"/api/v1/evaluations/{evaluation.id}", headers=auth)).json()
    places = {c["id"]: (c["start"], c["end"]) for c in detail["passages"]}
    ask = {"evaluation_id": evaluation.id, "question": "Which payment services did they build?"}
    answer = (await post("copilot/query", ask)).json()
    assert answer["found"] and answer["source"] == "template"
    for c in answer["citations"]:
        start, end = places[c["id"]]
        assert detail["raw_text"][start:end] == c["text"]
    ask["question"] = "Cardiology certificates?"
    answer = (await post("copilot/query", ask)).json()  # AI is off: closest passages, no claim
    assert answer["statements"] == [] and answer["citations"] and answer["source"] == "template"
    assert (await post("copilot/query", {**ask, "evaluation_id": "other"})).status_code == 404

    # With AI off the text stays a template. With an outside model the daily limit counts.
    write = f"evaluations/{evaluation.id}/write"
    assert (await post(write)).json()["source"] == "template"
    monkeypatch.setattr(settings, "LLM_PROVIDER", "groq")
    monkeypatch.setattr(settings, "GROQ_API_KEY", "test-key")
    async with AsyncSessionLocal() as db:
        user = await db.get(User, user_id)
        assert user
        user.daily_token_usage = settings.DAILY_TOKEN_BUDGET
        user.last_token_reset_at = datetime.now(UTC)
        await db.commit()
    assert (await post(write)).status_code == 429

    # A result saved by an older version asks for a new screening instead of failing.
    async with AsyncSessionLocal() as db:
        old = await db.get(Evaluation, evaluation.id)
        assert old
        old.breakdown_json = {"skills": {"score": 0.9}}
        await db.commit()
    assert (await post(what_if)).status_code == 409
    listed = await async_client.get(f"/api/v1/evaluations/job/{job_id}", headers=auth)
    assert listed.json()[0]["must_have_coverage"] is None


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("Maria Lopez\nmaria.lopez@", "Muhammad Hussain\nmuhammad@"),
        ("Maria Lopez\nmaria.lopez@", "Ruby Chase\nruby@"),  # a name that is also a skill
        ("State University", "Howard University"),
        ("State University", "Harvard University"),
        ("Backend engineer who", "Chairwoman of the sorority, backend engineer who"),
    ],
)
def test_who_someone_is_does_not_change_the_result(old: str, new: str) -> None:
    """scripts/measure_quality.py fairness does the same on hundreds of real resumes."""
    job = JOB.model_copy(update={"must_have_skills": ["Python", "PostgreSQL", "Ruby"]})
    assert old in RESUME
    before, after = check(RESUME, job), check(RESUME.replace(old, new), job)
    assert status_of(after) == status_of(before)
    assert after.score == before.score


def test_personal_details_are_not_a_name() -> None:
    text = "Asha V M Supervisor\nasha@example.com\nIndian Male\nProfile\nReliable worker."
    assert parse_text(text, 1, "r").pii.name is None
