from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query, status

from src.audit import crud
from src.audit.schemas import AuditLogCreate, AuditLogResponse
from src.database import db_dependency
from src.sercurity.oauth2 import get_current_reviewer

audit_router = APIRouter(
    prefix="/audit-logs",
    tags=["Audit Logs"],
    dependencies=[Depends(get_current_reviewer)],
)


@audit_router.post("", response_model=AuditLogResponse, status_code=status.HTTP_201_CREATED)
async def create_audit_log(db: db_dependency, payload: AuditLogCreate):
    return await crud.create_audit_log(db, payload)


@audit_router.get("")
async def list_audit_logs(
    db: db_dependency,
    entity_type: str | None = Query(default=None),
    entity_id: UUID | None = Query(default=None),
    action: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
):
    items, total = await crud.list_audit_logs(
        db,
        entity_type=entity_type,
        entity_id=entity_id,
        action=action,
        limit=limit,
        offset=offset,
    )
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [AuditLogResponse.model_validate(i) for i in items],
    }


@audit_router.get("/{log_id}", response_model=AuditLogResponse)
async def get_audit_log(db: db_dependency, log_id: UUID):
    log = await crud.get_audit_log(db, log_id)
    if not log:
        raise HTTPException(status_code=404, detail="Audit log not found")
    return log
