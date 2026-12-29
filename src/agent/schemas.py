import re
from datetime import date
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ExtractedLineItem(BaseModel):
    """A single line item extracted from an invoice."""

    model_config = ConfigDict(str_strip_whitespace=True)

    description: str = Field(
        ...,
        min_length=1,
        max_length=500,
        description="Item or service description exactly as shown on the invoice.",
    )
    quantity: Decimal = Field(
        ...,
        description="Numeric quantity billed only, without units (e.g., 40 instead of '40m'). Must be greater than 0.",
    )
    unit_price: Decimal = Field(
        ...,
        description="Price per unit before tax.",
    )
    line_total: Decimal = Field(
        ...,
        description="Total amount for this line item as printed on the invoice.",
    )

    @field_validator("quantity", mode="before")
    @classmethod
    def strip_units_from_quantity(cls, v):
        if isinstance(v, str):
            match = re.search(r"-?\d+(?:\.\d+)?", v.replace(",", ""))
            if match:
                return Decimal(match.group(0))
        return v

    @field_validator("quantity")
    @classmethod
    def quantity_must_be_positive(cls, v: Decimal) -> Decimal:
        if v <= 0:
            raise ValueError("quantity must be greater than 0")
        return v

    @field_validator("unit_price", "line_total")
    @classmethod
    def amounts_non_negative(cls, v: Decimal) -> Decimal:
        if v < 0:
            raise ValueError("amount must be non-negative")
        return v


class ExtractedInvoiceData(BaseModel):
    """Strict output schema for LLM-extracted invoice data.

    Note: Math verification (quantity * unit_price == line_total,
    sum(line_items) == subtotal, subtotal + tax_amount == total_amount)
    is intentionally handled separately by deterministic Python code
    after extraction so discrepancies are flagged rather than hidden.
    """

    model_config = ConfigDict(str_strip_whitespace=True)

    vendor_name: str = Field(
        ...,
        min_length=1,
        max_length=255,
        description="Legal or trading name of the vendor issuing the invoice.",
    )
    invoice_number: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="Unique invoice identifier printed on the document.",
    )
    invoice_date: date = Field(
        ...,
        description="Date the invoice was issued (YYYY-MM-DD).",
    )
    due_date: Optional[date] = Field(
        default=None,
        description="Payment due date if specified (YYYY-MM-DD).",
    )
    currency: str = Field(
        default="USD",
        min_length=3,
        max_length=3,
        description="3-letter ISO 4217 currency code (e.g., USD, EUR, NGN, GBP).",
    )
    line_items: list[ExtractedLineItem] = Field(
        ...,
        min_length=1,
        description="List of billed line items.",
    )
    subtotal: Decimal = Field(
        ...,
        description="Sum of line items before tax as printed on the invoice.",
    )
    tax_amount: Decimal = Field(
        default=Decimal("0.00"),
        description="Total tax/VAT amount as printed on the invoice.",
    )
    total_amount: Decimal = Field(
        ...,
        description="Final grand total payable as printed on the invoice.",
    )
    confidence_score: float = Field(
        ...,
        description="Self-reported extraction confidence between 0.0 and 1.0.",
    )
    notes: Optional[str] = Field(
        default=None,
        max_length=1000,
        description="Optional extraction warnings (e.g., blurry scan, missing due date).",
    )

    @field_validator("currency")
    @classmethod
    def uppercase_currency(cls, v: str) -> str:
        code = v.upper()
        if not code.isalpha():
            raise ValueError("currency must be a 3-letter ISO 4217 code (e.g., USD)")
        return code

    @field_validator("subtotal", "tax_amount", "total_amount")
    @classmethod
    def invoice_amounts_non_negative(cls, v: Decimal) -> Decimal:
        if v < 0:
            raise ValueError("amount must be non-negative")
        return v

    @field_validator("confidence_score")
    @classmethod
    def confidence_in_range(cls, v: float) -> float:
        if not 0.0 <= v <= 1.0:
            raise ValueError("confidence_score must be between 0.0 and 1.0")
        return v