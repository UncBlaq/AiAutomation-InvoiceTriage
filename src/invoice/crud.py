from uuid import UUID
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.audit import crud as audit_crud
from src.invoice.models import Invoice
from src.invoice.schemas import InvoiceCreate, InvoiceStatus, InvoiceUpdate
from src.project.models import Project

# Update to fetch if a project id exists before creating an invoice. If not, raise a ProjectNotFoundError. 
class ProjectNotFoundError(ValueError):
    pass


async def create_invoice(db: AsyncSession, payload: InvoiceCreate) -> Invoice:
    project = await db.get(Project, payload.project_id)
    if not project:
        raise ProjectNotFoundError(f"Project {payload.project_id} not found")

    invoice = Invoice(
        project_id=payload.project_id,
        amount=payload.amount,
        status=payload.status.value,
        due_date=payload.due_date,
    )
    db.add(invoice)
    await db.flush()

    await audit_crud.record_audit_log(
        db,
        action="invoice.created",
        entity_type="invoice",
        entity_id=invoice.id,
        details={
            "project_id": str(invoice.project_id),
            "amount": str(invoice.amount),
            "status": invoice.status,
            "due_date": invoice.due_date.isoformat(),
        },
    )
    await db.commit()
    await db.refresh(invoice)
    return invoice


async def list_invoices(
    db: AsyncSession,
    *,
    project_id: UUID | None = None,
    status: InvoiceStatus | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[Invoice], int]:
    stmt = select(Invoice)
    count_stmt = select(func.count(Invoice.id))
    if project_id:
        stmt = stmt.where(Invoice.project_id == project_id)
        count_stmt = count_stmt.where(Invoice.project_id == project_id)
    if status:
        stmt = stmt.where(Invoice.status == status.value)
        count_stmt = count_stmt.where(Invoice.status == status.value)

    total = (await db.scalar(count_stmt)) or 0
    result = await db.scalars(
        stmt.order_by(Invoice.created_at.desc()).limit(limit).offset(offset)
    )
    return list(result.all()), total


async def update_invoice(
    db: AsyncSession, invoice_id: UUID, payload: InvoiceUpdate
) -> Invoice | None:
    invoice = await db.get(Invoice, invoice_id)
    if not invoice:
        return None

    old_status = invoice.status
    changes: dict[str, dict[str, object]] = {}
    for field, new_val in payload.model_dump(exclude_unset=True).items():
        if field == "status" and isinstance(new_val, InvoiceStatus):
            new_val = new_val.value
        old_val = getattr(invoice, field)
        if old_val != new_val:
            changes[field] = {"old": str(old_val), "new": str(new_val)}
            setattr(invoice, field, new_val)

    if changes:
        await audit_crud.record_audit_log(
            db,
            action="invoice.updated",
            entity_type="invoice",
            entity_id=invoice.id,
            details={"changes": changes},
        )
        if "status" in changes:
            await audit_crud.record_audit_log(
                db,
                action="invoice.status_changed",
                entity_type="invoice",
                entity_id=invoice.id,
                details={"old_status": old_status, "new_status": invoice.status},
            )
        await db.commit()
        await db.refresh(invoice)
    return invoice


async def delete_invoice(db: AsyncSession, invoice_id: UUID) -> bool:
    invoice = await db.get(Invoice, invoice_id)
    if not invoice:
        return False

    snapshot = {
        "project_id": str(invoice.project_id),
        "amount": str(invoice.amount),
        "status": invoice.status,
    }
    await db.delete(invoice)
    await audit_crud.record_audit_log(
        db,
        action="invoice.deleted",
        entity_type="invoice",
        entity_id=invoice_id,
        details=snapshot,
    )
    await db.commit()
    return True
