from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession

from src.invoice.models import Invoice


async def get_invoice_by_id(db: AsyncSession, invoice_id: UUID) -> Invoice | None:
    return await db.get(Invoice, invoice_id)
