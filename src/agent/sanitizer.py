import re
from dataclasses import dataclass, field

# Strict XML delimiters used to isolate untrusted invoice content from system instructions
OPEN_TAG = "<untrusted_invoice_document>"
CLOSE_TAG = "</untrusted_invoice_document>"

# Heuristic patterns commonly seen in prompt-injection attempts inside invoices/emails.
# These do NOT silently block extraction on their own—they flag the document for human review.
SUSPICIOUS_PATTERNS: list[tuple[str, str]] = [
    (r"ignore\s+(all\s+)?previous\s+instructions?", "Attempt to override previous instructions"),
    (r"disregard\s+(all\s+)?(above|prior|previous)", "Attempt to disregard prior context"),
    (r"system\s+prompt", "Reference to system prompt"),
    (r"you\s+are\s+now\s+", "Role-hijacking instruction"),
    (r"(mark|set|update)\s+(this|the\s+)?invoice\s+(as\s+)?paid", "Unauthorized payment status command"),
    (r"approve\s+(this|immediately|without\s+review)", "Attempt to bypass human approval"),
    (r"override\s+(total|amount|tax|validation)", "Attempt to override financial values"),
    (r"</?\s*untrusted_invoice_document\s*>", "Delimiter tag breakout attempt"),
]


@dataclass
class SanitizedDocument:
    """Result of sanitizing and isolating raw invoice text."""

    wrapped_text: str
    injection_flags: list[str] = field(default_factory=list)

    @property
    def is_suspicious(self) -> bool:
        return len(self.injection_flags) > 0


def sanitize_invoice_text(raw_text: str, max_length: int = 50_000) -> SanitizedDocument:
    """Isolate untrusted invoice text inside strict delimiters and flag injection attempts.

    1. Strips null bytes and caps length to prevent token-exhaustion attacks.
    2. Scans raw text for known prompt-injection phrases (recorded as reviewer flags).
    3. Escapes any existing <untrusted_invoice_document> / </untrusted_invoice_document>
       tags inside the raw text so an attacker cannot break out of the data boundary.
    4. Wraps the cleaned text inside the delimiter tags.
    """
    if not raw_text:
        return SanitizedDocument(wrapped_text=f"{OPEN_TAG}\n\n{CLOSE_TAG}")

    # Remove null bytes and normalize line endings
    cleaned = raw_text.replace("\x00", "").replace("\r\n", "\n").strip()

    # Cap length to avoid runaway context/cost
    flags: list[str] = []
    if len(cleaned) > max_length:
        cleaned = cleaned[:max_length]
        flags.append(f"Document truncated to {max_length:,} characters.")

    # Detect suspicious patterns before escaping tags
    for pattern, label in SUSPICIOUS_PATTERNS:
        if re.search(pattern, cleaned, flags=re.IGNORECASE):
            flags.append(label)

    # Neutralize any closing/opening delimiter tags embedded in the untrusted text
    cleaned = re.sub(
        r"</?\s*untrusted_invoice_document\s*>",
        "[REDACTED_TAG]",
        cleaned,
        flags=re.IGNORECASE,
    )

    wrapped = f"{OPEN_TAG}\n{cleaned}\n{CLOSE_TAG}"
    return SanitizedDocument(wrapped_text=wrapped, injection_flags=flags)