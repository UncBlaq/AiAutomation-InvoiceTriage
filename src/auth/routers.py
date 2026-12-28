from fastapi import APIRouter, HTTPException, status

from src.auth import crud
from src.auth.schemas import LoginRequest, ReviewerCreate, ReviewerResponse, TokenResponse
from src.database import db_dependency
from src.sercurity.oauth2 import create_access_token, create_refresh_token

auth_router = APIRouter(prefix="/auth", tags=["Auth"])


@auth_router.post(
    "/reviewers",
    response_model=ReviewerResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_reviewer(db: db_dependency, payload: ReviewerCreate):
    try:
        return await crud.create_reviewer(db, payload)
    except crud.DuplicateReviewerError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc


@auth_router.post("/login", response_model=TokenResponse, status_code=status.HTTP_200_OK)
async def login(db: db_dependency, payload: LoginRequest):
    reviewer = await crud.authenticate_reviewer(db, payload.email, payload.password)
    if not reviewer:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token = create_access_token(subject=reviewer.email, role=reviewer.role)
    refresh_token = create_refresh_token(subject=reviewer.email, role=reviewer.role)
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer",
        user=ReviewerResponse.model_validate(reviewer),
    )
