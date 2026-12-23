"""Questions about one candidate, answered only from that candidate's resume."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.v1.schemas import CopilotCitation, CopilotQueryRequest, CopilotQueryResponse
from app.auth.dependencies import Blind, get_current_user
from app.core.privacy import blind
from app.core.screening import ask_about
from app.db.models import Evaluation, User
from app.db.session import get_db
from app.llm.writer import dump

router = APIRouter(prefix="/copilot", tags=["copilot"])


@router.post("/query", response_model=CopilotQueryResponse)
async def query_copilot(
    payload: CopilotQueryRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    is_blind: Blind = False,
) -> CopilotQueryResponse:
    """Checked statements with the passages they came from, or found=false."""
    evaluation = await db.scalar(
        select(Evaluation)
        .options(selectinload(Evaluation.resume))
        .where(Evaluation.id == payload.evaluation_id, Evaluation.user_id == current_user.id)
    )
    if evaluation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Candidate not found")
    statements, passages, source, pii = await ask_about(
        db, evaluation, current_user, payload.question
    )
    await db.commit()  # keeps the count of AI tokens used today
    response = CopilotQueryResponse(
        found=bool(passages),
        statements=dump(statements),
        citations=[CopilotCitation(id=p.id, section=p.section, text=p.text) for p in passages],
        source=source,
    )
    return CopilotQueryResponse(**blind(response.model_dump(), pii)) if is_blind else response
