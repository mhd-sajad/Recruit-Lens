"""Phase 2 Extras & Hardening Comprehensive Test Suite.

Verifies:
1. Grounded Copilot Q&A: answers with chunk citations and enforces 'not found in this resume' rule.
2. Blind Mode Guardrails: scrubs name, email, phone, and educational institutions from prompts.
"""

import pytest

from app.core.models import ContactPII
from app.db.models import (
    Evaluation,
    EvidenceChunkModel,
    Job,
    Resume,
    User,
)
from app.db.session import AsyncSessionLocal
from app.llm.copilot import answer_copilot_query
from app.llm.guardrails import redact_pii_blind_mode
from app.llm.provider import BaseLLMProvider, LLMResponse


class MockLLMProvider(BaseLLMProvider):
    """Mock LLM Provider returning deterministic cited answers for testing."""

    def __init__(
        self, answer: str = "The candidate has 6 years of Go and Kafka experience [c_01]."
    ) -> None:
        self.answer = answer

    @property
    def provider_name(self) -> str:
        return "mock"

    async def complete(
        self,
        prompt: str,
        system_prompt: str = "",
        json_mode: bool = True,
        max_tokens: int = 1024,
        temperature: float = 0.1,
    ) -> LLMResponse:
        return LLMResponse(
            content=self.answer,
            model="mock-model",
            prompt_tokens=10,
            completion_tokens=10,
        )


@pytest.mark.asyncio
async def test_copilot_answers_with_chunk_citations() -> None:
    """Copilot answers with explicit chunk citations [c_01] when evidence exists."""
    async with AsyncSessionLocal() as db_session:
        user = User(
            id="user-copilot-test",
            email="copilot_tester@recruitlens.local",
            hashed_password="hash",
            full_name="Copilot Tester",
            role="recruiter",
            is_active=True,
        )
        db_session.add(user)

        job = Job(
            id="job-copilot-1",
            user_id=user.id,
            title="Streaming Engineer",
            department="Infra",
            raw_text="Job description for streaming engineer",
            requirements_json={},
            weights_json={},
            status="active",
        )
        db_session.add(job)

        resume = Resume(
            id="resume-copilot-1",
            user_id=user.id,
            job_id=job.id,
            filename="engineer.pdf",
            file_hash="hash123",
            status="parsed",
            storage_backend="local",
            storage_path="/tmp/engineer.pdf",
            raw_text="Alex Vance has 6 years Go distributed systems and Kafka pipeline experience.",
        )
        db_session.add(resume)
        await db_session.flush()

        chunk = EvidenceChunkModel(
            resume_id=resume.id,
            chunk_index=1,
            section="experience",
            text="Alex Vance has 6 years Go distributed systems and Kafka pipeline experience at scale.",
        )
        db_session.add(chunk)

        evaluation = Evaluation(
            id="eval-copilot-1",
            job_id=job.id,
            resume_id=resume.id,
            user_id=user.id,
            total_score=88.5,
            tier="FastTrack",
            confidence=1.0,
            stage="screened",
            evidence_hash="ev_hash_copilot_1",
        )
        db_session.add(evaluation)
        await db_session.commit()

        provider = MockLLMProvider("The candidate has 6 years of Go and Kafka experience [c_01].")
        resp = await answer_copilot_query(
            query="What Go and Kafka experience does the candidate have?",
            evaluation_id=evaluation.id,
            candidate_id=None,
            user_id=user.id,
            db=db_session,
            blind_mode=False,
            provider=provider,
        )

        assert resp.found_in_resume is True
        assert "[c_01]" in resp.answer
        assert len(resp.citations) >= 1
        assert resp.citations[0].chunk_id == "c_01"


@pytest.mark.asyncio
async def test_copilot_returns_not_found_when_evidence_missing() -> None:
    """Copilot returns strict 'Information not found in this resume' when query concepts are absent."""
    async with AsyncSessionLocal() as db_session:
        user = User(
            id="user-copilot-absent",
            email="absent_tester@recruitlens.local",
            hashed_password="hash",
            full_name="Absent Tester",
            role="recruiter",
            is_active=True,
        )
        db_session.add(user)

        job = Job(
            id="job-copilot-absent",
            user_id=user.id,
            title="Frontend Specialist",
            department="UI",
            raw_text="Frontend UI role",
            requirements_json={},
            weights_json={},
            status="active",
        )
        db_session.add(job)

        resume = Resume(
            id="resume-copilot-absent",
            user_id=user.id,
            job_id=job.id,
            filename="frontend.pdf",
            file_hash="hashabc",
            status="parsed",
            storage_backend="local",
            storage_path="/tmp/frontend.pdf",
            raw_text="Worked on CSS, React, and HTML5 layout designs.",
        )
        db_session.add(resume)
        await db_session.flush()

        chunk = EvidenceChunkModel(
            resume_id=resume.id,
            chunk_index=1,
            section="skills",
            text="Proficient in React, CSS3 animations, and Tailwind styling.",
        )
        db_session.add(chunk)

        evaluation = Evaluation(
            id="eval-copilot-absent",
            job_id=job.id,
            resume_id=resume.id,
            user_id=user.id,
            total_score=70.0,
            tier="Interview",
            confidence=1.0,
            stage="screened",
            evidence_hash="ev_hash_copilot_absent",
        )
        db_session.add(evaluation)
        await db_session.commit()

        resp = await answer_copilot_query(
            query="Does the candidate have quantum computing or Q# experience?",
            evaluation_id=evaluation.id,
            candidate_id=None,
            user_id=user.id,
            db=db_session,
            blind_mode=False,
        )

        assert resp.found_in_resume is False
        assert "Information not found in this resume" in resp.answer
        assert len(resp.citations) == 0


def test_blind_mode_scrubs_name_email_phone_institution() -> None:
    """Blind mode redaction scrubs candidate identity, email, phone, and university institutions."""
    raw_sample = (
        "Candidate Sarah Connor, email: sarah.c@cyberdyne.org, phone: (415) 555-2671. "
        "Graduated from Stanford University with a B.S. in Computer Science. "
        "Lives at 742 Evergreen Terrace. DOB: 1984-05-12. She worked as Lead Architect."
    )
    pii = ContactPII(
        name="Sarah Connor",
        email="sarah.c@cyberdyne.org",
        phone="(415) 555-2671",
        location="742 Evergreen Terrace",
    )

    redacted = redact_pii_blind_mode(
        text=raw_sample,
        pii=pii,
        redact_institutions=True,
        candidate_name="Sarah Connor",
    )

    assert "Sarah Connor" not in redacted
    assert "sarah.c@cyberdyne.org" not in redacted
    assert "(415) 555-2671" not in redacted
    assert "Stanford University" not in redacted
    assert "742 Evergreen Terrace" not in redacted
    assert "[EMAIL REDACTED]" in redacted
    assert "[PHONE REDACTED]" in redacted
    assert "[INSTITUTION REDACTED]" in redacted
