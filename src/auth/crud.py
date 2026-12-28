from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.audit import crud as audit_crud
from src.auth.models import Reviewer
from src.auth.schemas import ReviewerCreate
from src.sercurity.hash import Hash


class DuplicateReviewerError(ValueError):
    pass


async def get_reviewer_by_email(db: AsyncSession, email: str) -> Reviewer | None:
    normalized = email.strip().lower()
    return await db.scalar(select(Reviewer).where(Reviewer.email == normalized))


async def create_reviewer(db: AsyncSession, payload: ReviewerCreate) -> Reviewer:
    existing = await get_reviewer_by_email(db, payload.email)
    if existing:
        raise DuplicateReviewerError(f"Reviewer with email '{payload.email}' already exists.")

    reviewer = Reviewer(
        email=payload.email,
        full_name=payload.full_name,
        hashed_password=Hash.bcrypt(payload.password),
        role="reviewer",
    )
    db.add(reviewer)
    await db.flush()

    await audit_crud.record_audit_log(
        db,
        action="reviewer.created",
        entity_type="reviewer",
        entity_id=reviewer.id,
        details={"email": reviewer.email, "role": reviewer.role},
    )
    await db.commit()
    await db.refresh(reviewer)
    return reviewer


async def authenticate_reviewer(
    db: AsyncSession, email: str, password: str
) -> Reviewer | None:
    reviewer = await get_reviewer_by_email(db, email)
    if not reviewer or not reviewer.is_active:
        return None
    if not Hash.verify(password, reviewer.hashed_password):
        return None
    return reviewer
