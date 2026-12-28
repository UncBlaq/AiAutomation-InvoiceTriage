from datetime import date, datetime, timezone
from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from src.agent.extractor import triage_invoice
from src.sercurity.oauth2 import get_current_reviewer
from src.audit.models import AuditLog
from src.database import db_dependency
from src.invoice import crud, utils
from src.invoice.models import Invoice, InvoiceTriageRecord
from src.invoice.schemas import InvoiceCreate, InvoiceResponse, InvoiceStatus, InvoiceUpdate

invoice_router = APIRouter(
    prefix="/invoices",
    tags=["Invoices"],
    dependencies=[Depends(get_current_reviewer)],
)


# ---------------------------------------------------------------------------
# Triage Schemas
# ---------------------------------------------------------------------------


class TriageRequest(BaseModel):
    raw_text: str = Field(..., min_length=10, max_length=20000)
    project_id: Optional[UUID] = None


class DecisionRequest(BaseModel):
    decision: Literal["approved", "rejected"]
    project_id: Optional[UUID] = None
    note: Optional[str] = Field(default=None, max_length=1000)


class TriageResponse(BaseModel):
    id: UUID
    project_id: Optional[UUID]
    invoice_id: Optional[UUID]
    status: str
    recommended_action: str
    is_duplicate: bool
    math_valid: bool
    injection_flags: list[str]
    idempotency_hash: str
    extracted: dict
    validation: dict


def _to_triage_response(record: InvoiceTriageRecord) -> TriageResponse:
    return TriageResponse(
        id=record.id,
        project_id=record.project_id,
        invoice_id=record.invoice_id,
        status=record.status,
        recommended_action=record.recommended_action,
        is_duplicate=record.is_duplicate,
        math_valid=record.math_valid,
        injection_flags=record.injection_flags,
        idempotency_hash=record.idempotency_hash,
        extracted=record.extracted_payload,
        validation=record.validation_payload,
    )


# ---------------------------------------------------------------------------
# Existing Invoice Endpoints (POST / GET list)
# ---------------------------------------------------------------------------

@invoice_router.post("", response_model=InvoiceResponse, status_code=status.HTTP_201_CREATED)
async def create_invoice(db: db_dependency, payload: InvoiceCreate):
    try:
        return await crud.create_invoice(db, payload)
    except crud.ProjectNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@invoice_router.get("")
async def list_invoices(
    db: db_dependency,
    project_id: UUID | None = Query(default=None),
    status_filter: InvoiceStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
):
    items, total = await crud.list_invoices(
        db, project_id=project_id, status=status_filter, limit=limit, offset=offset
    )
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [InvoiceResponse.model_validate(i) for i in items],
    }


# ---------------------------------------------------------------------------
# Human-in-the-Loop Triage Endpoints (MUST stay above /{invoice_id})
# ---------------------------------------------------------------------------

@invoice_router.post("/triage", response_model=TriageResponse, status_code=status.HTTP_201_CREATED)
async def submit_invoice_for_triage(db: db_dependency, payload: TriageRequest):
    result = await db.execute(select(InvoiceTriageRecord.idempotency_hash))
    existing_hashes = set(result.scalars().all())

    proposal = triage_invoice(payload.raw_text, existing_hashes=existing_hashes)

    record = InvoiceTriageRecord(
        project_id=payload.project_id,
        idempotency_hash=proposal.validation.idempotency_hash,
        vendor_name=proposal.extracted.vendor_name,
        invoice_number=proposal.extracted.invoice_number,
        currency=proposal.extracted.currency,
        total_amount=proposal.extracted.total_amount,
        due_date=proposal.extracted.due_date,
        extracted_payload=proposal.extracted.model_dump(mode="json"),
        validation_payload=proposal.validation.model_dump(mode="json"),
        injection_flags=proposal.injection_flags,
        math_valid=proposal.validation.math_valid,
        is_duplicate=proposal.validation.is_duplicate,
        recommended_action=proposal.recommended_action,
        status="pending_review",
    )
    db.add(record)
    await db.flush()

    db.add(
        AuditLog(
            action="INVOICE_TRIAGE_PROPOSED",
            entity_type="invoice_triage",
            entity_id=record.id,
            details={
                "recommended_action": record.recommended_action,
                "math_valid": record.math_valid,
                "is_duplicate": record.is_duplicate,
                "injection_flags": record.injection_flags,
            },
        )
    )
    await db.commit()
    await db.refresh(record)
    return _to_triage_response(record)


@invoice_router.get("/triage", response_model=list[TriageResponse])
async def list_triage_queue(
    db: db_dependency,
    status_filter: Optional[Literal["pending_review", "approved", "rejected"]] = Query(
        default="pending_review", alias="status"
    ),
):
    stmt = select(InvoiceTriageRecord).order_by(InvoiceTriageRecord.created_at.desc())
    if status_filter is not None:
        stmt = stmt.where(InvoiceTriageRecord.status == status_filter)
    result = await db.execute(stmt)
    return [_to_triage_response(r) for r in result.scalars().all()]


@invoice_router.post("/triage/{record_id}/decision", response_model=TriageResponse)
async def decide_invoice(
    db: db_dependency,
    record_id: UUID,
    payload: DecisionRequest,
    reviewer: str = Depends(get_current_reviewer),
):
    record = await db.get(InvoiceTriageRecord, record_id)
    if not record:
        raise HTTPException(status_code=404, detail="Triage record not found.")

    if record.status != "pending_review":
        raise HTTPException(
            status_code=409,
            detail=f"Record already finalized with status '{record.status}'.",
        )

    if payload.decision == "approved":
        target_project_id = payload.project_id or record.project_id
        if not target_project_id:
            raise HTTPException(
                status_code=400,
                detail="project_id is required to approve and create an Invoice.",
            )
        if record.total_amount <= 0:
            raise HTTPException(
                status_code=400,
                detail="Cannot create an Invoice with total_amount <= 0.",
            )

        new_invoice = Invoice(
            project_id=target_project_id,
            amount=record.total_amount,
            status="pending",
            due_date=record.due_date or date.today(),
        )
        db.add(new_invoice)
        await db.flush()
        record.project_id = target_project_id
        record.invoice_id = new_invoice.id

    record.status = payload.decision
    record.reviewed_by = reviewer
    record.review_note = payload.note
    record.reviewed_at = datetime.now(timezone.utc)

    db.add(
        AuditLog(
            action=f"INVOICE_TRIAGE_{payload.decision.upper()}",
            entity_type="invoice_triage",
            entity_id=record.id,
            details={
                "reviewer": reviewer,
                "note": payload.note,
                "invoice_id": str(record.invoice_id) if record.invoice_id else None,
            },
        )
    )
    await db.commit()
    await db.refresh(record)
    return _to_triage_response(record)


# ---------------------------------------------------------------------------
# Existing Invoice Endpoints (by ID)
# ---------------------------------------------------------------------------

@invoice_router.get("/{invoice_id}", response_model=InvoiceResponse)
async def get_invoice(db: db_dependency, invoice_id: UUID):
    invoice = await utils.get_invoice_by_id(db, invoice_id)
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")
    return invoice


@invoice_router.patch("/{invoice_id}", response_model=InvoiceResponse)
async def update_invoice(db: db_dependency, invoice_id: UUID, payload: InvoiceUpdate):
    invoice = await crud.update_invoice(db, invoice_id, payload)
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")
    return invoice


@invoice_router.delete("/{invoice_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_invoice(db: db_dependency, invoice_id: UUID):
    deleted = await crud.delete_invoice(db, invoice_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Invoice not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)