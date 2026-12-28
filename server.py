import os
from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID

from mcp.server.fastmcp import FastMCP


from src.audit import crud as audit_crud
from src.audit.schemas import AuditLogResponse
from src.database import get_db_context
from src.invoice import crud as invoice_crud, utils as invoice_utils
from src.invoice.schemas import InvoiceCreate, InvoiceResponse, InvoiceStatus, InvoiceUpdate
from src.project import crud as project_crud, utils as project_utils
from src.project.schemas import ProjectCreate, ProjectResponse, ProjectUpdate

mcp = FastMCP("dsel-invoice-triage-mcp")


@mcp.tool()
async def create_project(
    name: str, description: str | None = None, status: str = "active"
) -> dict[str, Any]:
    async with get_db_context() as db:
        project = await project_crud.create_project(
            db, ProjectCreate(name=name, description=description, status=status)
        )
        return ProjectResponse.model_validate(project).model_dump(mode="json")


@mcp.tool()
async def get_project(project_id: str) -> dict[str, Any]:
    async with get_db_context() as db:
        project = await project_utils.get_project_by_id(db, UUID(project_id))
        if not project:
            return {"error": f"Project {project_id} not found"}
        return ProjectResponse.model_validate(project).model_dump(mode="json")


@mcp.tool()
async def list_projects(
    status: str | None = None, limit: int = 50, offset: int = 0
) -> dict[str, Any]:
    async with get_db_context() as db:
        items, total = await project_crud.list_projects(
            db, status=status, limit=limit, offset=offset
        )
        return {
            "total": total,
            "items": [ProjectResponse.model_validate(p).model_dump(mode="json") for p in items],
        }


@mcp.tool()
async def update_project(
    project_id: str,
    name: str | None = None,
    description: str | None = None,
    status: str | None = None,
) -> dict[str, Any]:
    fields = {
        k: v
        for k, v in {"name": name, "description": description, "status": status}.items()
        if v is not None
    }
    async with get_db_context() as db:
        project = await project_crud.update_project(db, UUID(project_id), ProjectUpdate(**fields))
        if not project:
            return {"error": f"Project {project_id} not found"}
        return ProjectResponse.model_validate(project).model_dump(mode="json")


@mcp.tool()
async def create_invoice(
    project_id: str, amount: str, due_date: str, status: str = "pending"
) -> dict[str, Any]:
    async with get_db_context() as db:
        invoice = await invoice_crud.create_invoice(
            db,
            InvoiceCreate(
                project_id=UUID(project_id),
                amount=Decimal(amount),
                due_date=date.fromisoformat(due_date),
                status=InvoiceStatus(status),
            ),
        )
        return InvoiceResponse.model_validate(invoice).model_dump(mode="json")


@mcp.tool()
async def get_invoice(invoice_id: str) -> dict[str, Any]:
    async with get_db_context() as db:
        invoice = await invoice_utils.get_invoice_by_id(db, UUID(invoice_id))
        if not invoice:
            return {"error": f"Invoice {invoice_id} not found"}
        return InvoiceResponse.model_validate(invoice).model_dump(mode="json")


@mcp.tool()
async def list_invoices(
    project_id: str | None = None,
    status: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    async with get_db_context() as db:
        items, total = await invoice_crud.list_invoices(
            db,
            project_id=UUID(project_id) if project_id else None,
            status=InvoiceStatus(status) if status else None,
            limit=limit,
            offset=offset,
        )
        return {
            "total": total,
            "items": [InvoiceResponse.model_validate(i).model_dump(mode="json") for i in items],
        }


@mcp.tool()
async def update_invoice(
    invoice_id: str,
    amount: str | None = None,
    status: str | None = None,
    due_date: str | None = None,
) -> dict[str, Any]:
    fields: dict[str, Any] = {}
    if amount is not None:
        fields["amount"] = Decimal(amount)
    if status is not None:
        fields["status"] = InvoiceStatus(status)
    if due_date is not None:
        fields["due_date"] = date.fromisoformat(due_date)

    async with get_db_context() as db:
        invoice = await invoice_crud.update_invoice(db, UUID(invoice_id), InvoiceUpdate(**fields))
        if not invoice:
            return {"error": f"Invoice {invoice_id} not found"}
        return InvoiceResponse.model_validate(invoice).model_dump(mode="json")


@mcp.tool()
async def get_audit_logs(
    entity_type: str | None = None,
    entity_id: str | None = None,
    action: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    async with get_db_context() as db:
        items, total = await audit_crud.list_audit_logs(
            db,
            entity_type=entity_type,
            entity_id=UUID(entity_id) if entity_id else None,
            action=action,
            limit=limit,
            offset=offset,
        )
        return {
            "total": total,
            "items": [AuditLogResponse.model_validate(l).model_dump(mode="json") for l in items],
        }


if __name__ == "__main__":
    mcp.run()
