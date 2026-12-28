from contextlib import asynccontextmanager
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

from src.audit.routers import audit_router
from src.auth.routers import auth_router
from src.database import Base, engine
from src.invoice.routers import invoice_router
from src.project.routers import project_router
from dotenv import load_dotenv


load_dotenv(override=True)  # Load environment variables from .env file

# Fix sentry in later 


async def create_db():
    """Initialize database tables on startup"""
    async with engine.begin() as conn:
        from src.audit import models as _audit_models  # noqa: F401
        from src.auth import models as _auth_models  # noqa: F401
        from src.invoice import models as _invoice_models  # noqa: F401
        from src.project import models as _project_models  # noqa: F401

        await conn.run_sync(Base.metadata.create_all)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await create_db()
    yield
    await engine.dispose()


app = FastAPI(
    title="DSEL AI Automation & Invoice Triage API",
    description="Human-in-the-Loop Invoice & Project Expense Triage API for DSEL.",
    version="1.0.0",
    contact={
        "name": "JM Adereti",
        "email": "michealadereti484@gmail.com",
    },
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(project_router)
app.include_router(invoice_router)
app.include_router(audit_router)


@app.get("/health", tags=["Health"])
async def health_check():
    return {"status": "ok", "service": os.getenv("APP_NAME", "dsel-invoice-triage-api"), "version": "1.0.0"}


if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host=os.api_host,
        port=os.api_port,
        reload=True,
    )
