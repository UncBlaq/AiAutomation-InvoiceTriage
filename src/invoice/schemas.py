from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field


class InvoiceStatus(str, Enum):
    pending = "pending"
    paid = "paid"
    overdue = "overdue"


class InvoiceCreate(BaseModel):
    project_id: UUID
    amount: Decimal = Field(..., gt=0, max_digits=12, decimal_places=2)
    status: InvoiceStatus = InvoiceStatus.pending
    due_date: date


class InvoiceUpdate(BaseModel):
    amount: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)
    status: InvoiceStatus | None = None
    due_date: date | None = None


class InvoiceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    amount: Decimal
    status: InvoiceStatus
    due_date: date
    created_at: datetime
