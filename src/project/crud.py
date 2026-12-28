from uuid import UUID
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.audit import crud as audit_crud
from src.project.models import Project
from src.project.schemas import ProjectCreate, ProjectUpdate


async def create_project(db: AsyncSession, payload: ProjectCreate) -> Project:
    project = Project(
        name=payload.name,
        description=payload.description,
        status=payload.status,
    )
    db.add(project)
    await db.flush()

    await audit_crud.record_audit_log(
        db,
        action="project.created",
        entity_type="project",
        entity_id=project.id,
        details={"name": project.name, "status": project.status},
    )
    await db.commit()
    await db.refresh(project)
    return project


async def list_projects(
    db: AsyncSession, *, status: str | None = None, limit: int = 50, offset: int = 0
) -> tuple[list[Project], int]:
    stmt = select(Project)
    count_stmt = select(func.count(Project.id))
    if status:
        stmt = stmt.where(Project.status == status)
        count_stmt = count_stmt.where(Project.status == status)

    total = (await db.scalar(count_stmt)) or 0
    result = await db.scalars(
        stmt.order_by(Project.created_at.desc()).limit(limit).offset(offset)
    )
    return list(result.all()), total


async def update_project(
    db: AsyncSession, project_id: UUID, payload: ProjectUpdate
) -> Project | None:
    project = await db.get(Project, project_id)
    if not project:
        return None

    changes: dict[str, dict[str, object]] = {}
    for field, new_val in payload.model_dump(exclude_unset=True).items():
        old_val = getattr(project, field)
        if old_val != new_val:
            changes[field] = {"old": old_val, "new": new_val}
            setattr(project, field, new_val)

    if changes:
        await audit_crud.record_audit_log(
            db,
            action="project.updated",
            entity_type="project",
            entity_id=project.id,
            details={"changes": changes},
        )
        await db.commit()
        await db.refresh(project)
    return project


async def delete_project(db: AsyncSession, project_id: UUID) -> bool:
    project = await db.get(Project, project_id)
    if not project:
        return False

    snapshot = {"name": project.name, "status": project.status}
    await db.delete(project)
    await audit_crud.record_audit_log(
        db,
        action="project.deleted",
        entity_type="project",
        entity_id=project_id,
        details=snapshot,
    )
    await db.commit()
    return True
