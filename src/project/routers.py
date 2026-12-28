from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from src.database import db_dependency
from src.project import crud, utils
from src.project.schemas import ProjectCreate, ProjectResponse, ProjectUpdate
from src.sercurity.oauth2 import get_current_reviewer

project_router = APIRouter(
    prefix="/projects",
    tags=["Projects"],
    dependencies=[Depends(get_current_reviewer)],
)


@project_router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
async def create_project(db: db_dependency, payload: ProjectCreate):
    return await crud.create_project(db, payload)


@project_router.get("")
async def list_projects(
    db: db_dependency,
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
):
    items, total = await crud.list_projects(
        db, status=status_filter, limit=limit, offset=offset
    )
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [ProjectResponse.model_validate(i) for i in items],
    }


@project_router.get("/{project_id}", response_model=ProjectResponse)
async def get_project(db: db_dependency, project_id: UUID):
    project = await utils.get_project_by_id(db, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    return project


@project_router.patch("/{project_id}", response_model=ProjectResponse)
async def update_project(db: db_dependency, project_id: UUID, payload: ProjectUpdate):
    project = await crud.update_project(db, project_id, payload)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    return project


@project_router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project(db: db_dependency, project_id: UUID):
    deleted = await crud.delete_project(db, project_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Project not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
