import hashlib
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from src.agent.schemas import ExtractedInvoiceData

# Default tolerance of 2 cents to account for vendor rounding on tax/line items
DEFAULT_ROUNDING_TOLERANCE = Decimal("0.02")
TWO_PLACES = Decimal("0.01")


class ValidationReport(BaseModel):
    """Structured result returned by deterministic invoice guardrails."""

    model_config = ConfigDict(extra="forbid")

    is_valid: bool = Field(
        ...,
        description="True only when math checks pass and the invoice is not a duplicate.",
    )
    math_valid: bool = Field(
        ...,
        description="True when all line-item, subtotal, and grand-total checks pass.",
    )
    is_duplicate: bool = Field(
        default=False,
        description="True when an existing invoice matches this idempotency hash.",
    )
    idempotency_hash: str = Field(
        ...,
        description="Deterministic SHA-256 fingerprint for duplicate detection.",
    )
    expected_subtotal: Decimal = Field(
        ...,
        description="Sum of deterministically recalculated line-item totals.",
    )
    expected_total: Decimal = Field(
        ...,
        description="expected_subtotal + tax_amount.",
    )
    math_errors: list[str] = Field(
        default_factory=list,
        description="Hard math discrepancies that should block auto-triage.",
    )
    warnings: list[str] = Field(
        default_factory=list,
        description="Non-fatal notices for the human reviewer (e.g., due date missing, low confidence).",
    )


def _round_money(value: Decimal) -> Decimal:
    """Round a Decimal to 2 decimal places using standard HALF_UP accounting rounding."""
    return value.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def compute_idempotency_hash(invoice: ExtractedInvoiceData) -> str:
    """Generate a deterministic SHA-256 fingerprint for duplicate invoice detection.

    Normalizes text casing and whitespace so minor formatting differences
    (e.g., 'Acme Corp ' vs 'acme corp' or 'inv-001' vs 'INV-001') produce the exact same hash.
    """
    canonical = "|".join(
        [
            invoice.vendor_name.strip().lower(),
            invoice.invoice_number.strip().upper(),
            invoice.invoice_date.isoformat(),
            invoice.currency.strip().upper(),
            str(_round_money(invoice.total_amount)),
        ]
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def validate_invoice_math(
    invoice: ExtractedInvoiceData,
    tolerance: Decimal = DEFAULT_ROUNDING_TOLERANCE,
) -> tuple[bool, list[str], Decimal, Decimal]:
    """Deterministically verify line-item, subtotal, and grand-total arithmetic.

    Returns:
        (is_math_valid, errors, expected_subtotal, expected_total)
    """
    errors: list[str] = []
    calculated_subtotal = Decimal("0.00")

    for idx, item in enumerate(invoice.line_items, start=1):
        expected_line = _round_money(item.quantity * item.unit_price)
        reported_line = _round_money(item.line_total)
        diff = abs(expected_line - reported_line)

        if diff > tolerance:
            errors.append(
                f"Line item #{idx} ('{item.description[:40]}'): "
                f"{item.quantity} × {item.unit_price} = {expected_line}, "
                f"but invoice reports {reported_line} (diff: {diff})."
            )

        calculated_subtotal += reported_line

    calculated_subtotal = _round_money(calculated_subtotal)
    reported_subtotal = _round_money(invoice.subtotal)

    if abs(calculated_subtotal - reported_subtotal) > tolerance:
        errors.append(
            f"Subtotal mismatch: sum of line items is {calculated_subtotal}, "
            f"but invoice reports {reported_subtotal} "
            f"(diff: {abs(calculated_subtotal - reported_subtotal)})."
        )

    expected_total = _round_money(reported_subtotal + _round_money(invoice.tax_amount))
    reported_total = _round_money(invoice.total_amount)

    if abs(expected_total - reported_total) > tolerance:
        errors.append(
            f"Grand total mismatch: subtotal ({reported_subtotal}) + "
            f"tax ({_round_money(invoice.tax_amount)}) = {expected_total}, "
            f"but invoice reports {reported_total} "
            f"(diff: {abs(expected_total - reported_total)})."
        )

    return (len(errors) == 0, errors, calculated_subtotal, expected_total)


def validate_invoice(
    invoice: ExtractedInvoiceData,
    existing_hashes: Optional[set[str]] = None,
    tolerance: Decimal = DEFAULT_ROUNDING_TOLERANCE,
    low_confidence_threshold: float = 0.80,
) -> ValidationReport:
    """Run all deterministic guardrails against an extracted invoice.

    Args:
        invoice: Validated Pydantic object returned by the LLM extraction step.
        existing_hashes: Optional set of known idempotency hashes from PostgreSQL
            for fast in-memory duplicate checking.
        tolerance: Allowed rounding variance (default $0.02).
        low_confidence_threshold: Confidence score below which a reviewer warning is added.
    """
    math_valid, math_errors, expected_subtotal, expected_total = validate_invoice_math(
        invoice, tolerance=tolerance
    )
    idempotency_hash = compute_idempotency_hash(invoice)
    is_duplicate = bool(existing_hashes and idempotency_hash in existing_hashes)

    warnings: list[str] = []

    if is_duplicate:
        warnings.append(
            f"Duplicate invoice detected (hash prefix: {idempotency_hash[:12]}). "
            "Verify against existing records before approving."
        )

    if invoice.confidence_score < low_confidence_threshold:
        warnings.append(
            f"Low extraction confidence ({invoice.confidence_score:.2f} < "
            f"{low_confidence_threshold:.2f}). Manual verification recommended."
        )

    if invoice.due_date is None:
        warnings.append("Due date is missing on the invoice.")
    elif invoice.due_date < invoice.invoice_date:
        warnings.append(
            f"Due date ({invoice.due_date}) is earlier than invoice date ({invoice.invoice_date})."
        )

    if invoice.notes:
        warnings.append(f"Extractor note: {invoice.notes}")

    return ValidationReport(
        is_valid=math_valid and not is_duplicate,
        math_valid=math_valid,
        is_duplicate=is_duplicate,
        idempotency_hash=idempotency_hash,
        expected_subtotal=expected_subtotal,
        expected_total=expected_total,
        math_errors=math_errors,
        warnings=warnings,
    )



