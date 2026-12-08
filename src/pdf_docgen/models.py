"""Typed domain models and exact Decimal financial calculations."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Literal

CENT = Decimal("0.01")
HUNDRED = Decimal("100")


def quantize_money(amount: Decimal) -> Decimal:
    """Round a monetary Decimal value to 2 decimal places using ROUND_HALF_UP."""
    return amount.quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass(frozen=True, slots=True)
class CertificateRecord:
    """Validated data for a single personalized completion certificate."""

    recipient_name: str
    course_title: str
    completion_date: str
    issuer_name: str
    instructor_name: str
    credential_id: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize the certificate record to a JSON-compatible dictionary."""
        return asdict(self)


@dataclass(frozen=True, slots=True)
class InvoiceLineItem:
    """Single billable line item on an invoice."""

    description: str
    quantity: Decimal
    unit_price: Decimal

    @property
    def line_total(self) -> Decimal:
        """Exact quantized line total (`quantity * unit_price`)."""
        return quantize_money(self.quantity * self.unit_price)

    def to_dict(self) -> dict[str, Any]:
        """Serialize the line item with formatted string decimals."""
        return {
            "description": self.description,
            "quantity": str(self.quantity),
            "unit_price": f"{quantize_money(self.unit_price):.2f}",
            "line_total": f"{self.line_total:.2f}",
        }


@dataclass(frozen=True, slots=True)
class InvoiceRecord:
    """Grouped multi-line invoice with exact Decimal subtotal, discount, tax, and total."""

    invoice_number: str
    issue_date: str
    due_date: str
    seller_name: str
    seller_email: str
    client_name: str
    client_email: str
    currency: str
    tax_rate: Decimal
    discount: Decimal
    line_items: tuple[InvoiceLineItem, ...] = field(default_factory=tuple)

    @property
    def subtotal(self) -> Decimal:
        """Sum of all quantized line totals."""
        total = sum((item.line_total for item in self.line_items), Decimal("0.00"))
        return quantize_money(total)

    @property
    def discount_amount(self) -> Decimal:
        """Applied flat discount capped at the invoice subtotal."""
        capped = min(self.discount, self.subtotal)
        return quantize_money(max(capped, Decimal("0.00")))

    @property
    def taxable_amount(self) -> Decimal:
        """Subtotal after subtracting the applied discount."""
        return quantize_money(self.subtotal - self.discount_amount)

    @property
    def tax_amount(self) -> Decimal:
        """Tax calculated on the post-discount taxable amount."""
        return quantize_money(self.taxable_amount * self.tax_rate / HUNDRED)

    @property
    def total(self) -> Decimal:
        """Final payable invoice total (`taxable_amount + tax_amount`)."""
        return quantize_money(self.taxable_amount + self.tax_amount)

    def to_dict(self) -> dict[str, Any]:
        """Serialize the invoice and its computed totals."""
        return {
            "invoice_number": self.invoice_number,
            "issue_date": self.issue_date,
            "due_date": self.due_date,
            "seller_name": self.seller_name,
            "seller_email": self.seller_email,
            "client_name": self.client_name,
            "client_email": self.client_email,
            "currency": self.currency,
            "tax_rate": str(self.tax_rate),
            "discount": f"{self.discount_amount:.2f}",
            "subtotal": f"{self.subtotal:.2f}",
            "tax_amount": f"{self.tax_amount:.2f}",
            "total": f"{self.total:.2f}",
            "line_items": [item.to_dict() for item in self.line_items],
        }


@dataclass(frozen=True, slots=True)
class GeneratedDocSummary:
    """Metadata summary for a single generated PDF document."""

    document_type: Literal["certificate", "invoice"]
    identifier: str
    recipient_or_client: str
    filename: str
    file_size_bytes: int
    sha256: str
    total: str | None = None
    currency: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize summary to a dictionary, omitting unset optional fields."""
        data = asdict(self)
        return {key: value for key, value in data.items() if value is not None}


@dataclass(frozen=True, slots=True)
class BatchResult:
    """Summary returned after generating a batch of PDF documents and manifest."""

    document_type: Literal["certificate", "invoice"]
    count: int
    output_dir: str
    manifest_path: str
    theme_color: str
    generated_at: str
    documents: tuple[GeneratedDocSummary, ...] = field(default_factory=tuple)

    def to_dict(self) -> dict[str, Any]:
        """Serialize the batch result for manifest.json or API responses."""
        return {
            "document_type": self.document_type,
            "count": self.count,
            "output_dir": self.output_dir,
            "manifest_path": self.manifest_path,
            "theme_color": self.theme_color,
            "generated_at": self.generated_at,
            "documents": [doc.to_dict() for doc in self.documents],
        }
