"""Accounts, managed by an admin."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user, require_role
from app.auth.schemas import (
    PasswordChangeRequest,
    UserCreateRequest,
    UserResponse,
    UserUpdateRequest,
)
from app.auth.security import hash_password, validate_password_policy, verify_password
from app.db.models import AuditLog, RefreshTokenRecord, User
from app.db.session import get_db

router = APIRouter(prefix="/users", tags=["Users"])

Admin = Annotated[User, Depends(require_role(["admin"]))]
Db = Annotated[AsyncSession, Depends(get_db)]


def _checked(password: str) -> str:
    valid, reason = validate_password_policy(password)
    if not valid:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=reason)
    return hash_password(password)


async def _sign_out_everywhere(db: AsyncSession, user_id: str) -> None:
    await db.execute(
        update(RefreshTokenRecord)
        .where(RefreshTokenRecord.user_id == user_id)
        .values(is_revoked=True)
    )


def _log(actor: User, action: str, target_id: str, fields: list[str] | None = None) -> AuditLog:
    return AuditLog(
        user_id=actor.id,
        action=action,
        target_type="user",
        target_id=target_id,
        details_json={"changed": fields} if fields else {},
    )


@router.get("/", response_model=list[UserResponse])
async def list_users(admin: Admin, db: Db) -> list[User]:
    return list(await db.scalars(select(User).order_by(User.created_at)))


@router.post("/", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def create_user(payload: UserCreateRequest, admin: Admin, db: Db) -> User:
    email = payload.email.strip().lower()
    if await db.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="This email address has an account"
        )
    user = User(
        email=email,
        hashed_password=_checked(payload.password),
        full_name=payload.full_name,
        role=payload.role,
    )
    db.add(user)
    await db.flush()
    db.add(_log(admin, "create_user", user.id))
    await db.commit()
    return user


@router.post("/me/password", status_code=status.HTTP_204_NO_CONTENT)
async def change_own_password(
    payload: PasswordChangeRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Db,
) -> None:
    """Set a new password. Other devices have to sign in again."""
    if not verify_password(payload.current_password, current_user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="The current password is not right"
        )
    current_user.hashed_password = _checked(payload.new_password)
    await _sign_out_everywhere(db, current_user.id)
    db.add(_log(current_user, "change_password", current_user.id))
    await db.commit()


@router.put("/{user_id}", response_model=UserResponse)
async def update_user(user_id: str, payload: UserUpdateRequest, admin: Admin, db: Db) -> User:
    """Change someone's role, access or password. Admins cannot lock themselves out."""
    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if user.id == admin.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot change your own account here",
        )
    if payload.role is not None:
        user.role = payload.role
    if payload.is_active is not None:
        user.is_active = payload.is_active
    if payload.password is not None:
        user.hashed_password = _checked(payload.password)
    if payload.password is not None or payload.is_active is False:
        await _sign_out_everywhere(db, user.id)
    db.add(_log(admin, "update_user", user.id, sorted(payload.model_dump(exclude_none=True))))
    await db.commit()
    return user
