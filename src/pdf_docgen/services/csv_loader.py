"""CSV parsing and validation for certificate and grouped invoice inputs."""

from __future__ import annotations

import csv
import hashlib
import io
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import TextIO

from pdf_docgen.models import CertificateRecord, InvoiceLineItem, InvoiceRecord

CERTIFICATE_REQUIRED_COLUMNS: tuple[str, ...] = (
    "recipient_name",
    "course_title",
    "completion_date",
    "issuer_name",
    "instructor_name",
)

INVOICE_REQUIRED_COLUMNS: tuple[str, ...] = (
    "invoice_number",
    "issue_date",
    "due_date",
    "seller_name",
    "seller_email",
    "client_name",
    "client_email",
    "currency",
    "tax_rate",
    "discount",
    "item_description",
    "quantity",
    "unit_price",
)


class CSVValidationError(ValueError):
    """Raised when a CSV file fails structural, required-field, or numeric validation."""


def _read_text_from_source(source: Path | str | TextIO) -> str:
    """Read UTF-8 (with optional BOM) text from a file path, raw CSV string, or stream."""
    if isinstance(source, Path):
        if not source.exists():
            raise FileNotFoundError(f"CSV file not found: {source}")
        return source.read_text(encoding="utf-8-sig")
    if isinstance(source, str):
        return source.lstrip("\ufeff")
    content = source.read()
    return content.lstrip("\ufeff")


def _build_dict_reader(csv_text: str, required_columns: tuple[str, ...]) -> csv.DictReader[str]:
    """Create a DictReader and verify all required columns are present."""
    stripped = csv_text.strip()
    if not stripped:
        raise CSVValidationError("CSV input is empty.")

    reader = csv.DictReader(io.StringIO(csv_text))
    if reader.fieldnames is None:
        raise CSVValidationError("CSV input is missing a header row.")

    normalized_fields = [name.strip() for name in reader.fieldnames if name is not None]
    reader.fieldnames = normalized_fields

    missing = [col for col in required_columns if col not in normalized_fields]
    if missing:
        raise CSVValidationError(f"CSV is missing required column(s): {', '.join(missing)}")
    return reader


def _require_non_empty(row: dict[str, str | None], column: str, row_num: int) -> str:
    """Extract and trim a required string field from a CSV row."""
    raw = row.get(column)
    value = raw.strip() if raw is not None else ""
    if not value:
        raise CSVValidationError(f"Row {row_num}: '{column}' must not be empty.")
    return value


def _parse_decimal(
    raw_value: str | None,
    field_name: str,
    row_num: int,
    *,
    allow_zero: bool = True,
) -> Decimal:
    """Parse a finite non-negative Decimal from a CSV cell."""
    text = raw_value.strip() if raw_value is not None else ""
    if not text:
        raise CSVValidationError(f"Row {row_num}: '{field_name}' must not be empty.")
    try:
        value = Decimal(text)
    except InvalidOperation as exc:
        raise CSVValidationError(
            f"Row {row_num}: '{field_name}' value '{text}' is not a valid decimal number."
        ) from exc

    if not value.is_finite():
        raise CSVValidationError(f"Row {row_num}: '{field_name}' must be a finite number.")
    if value < Decimal("0") or (not allow_zero and value == Decimal("0")):
        comparator = "non-negative" if allow_zero else "greater than zero"
        raise CSVValidationError(f"Row {row_num}: '{field_name}' must be {comparator}.")
    return value


def _generate_credential_id(
    recipient_name: str,
    course_title: str,
    completion_date: str,
    issuer_name: str,
) -> str:
    """Generate a deterministic credential identifier when omitted from the CSV."""
    payload = "|".join([recipient_name, course_title, completion_date, issuer_name])
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()[:10].upper()
    return f"CERT-{digest}"


def parse_certificates_csv_text(csv_text: str) -> list[CertificateRecord]:
    """Parse certificate CSV content into validated CertificateRecord instances."""
    reader = _build_dict_reader(csv_text, CERTIFICATE_REQUIRED_COLUMNS)
    records: list[CertificateRecord] = []

    for row_num, row in enumerate(reader, start=2):
        # Skip completely blank lines
        if all((v or "").strip() == "" for v in row.values()):
            continue

        recipient_name = _require_non_empty(row, "recipient_name", row_num)
        course_title = _require_non_empty(row, "course_title", row_num)
        completion_date = _require_non_empty(row, "completion_date", row_num)
        issuer_name = _require_non_empty(row, "issuer_name", row_num)
        instructor_name = _require_non_empty(row, "instructor_name", row_num)

        raw_cred = (row.get("credential_id") or "").strip()
        credential_id = raw_cred or _generate_credential_id(
            recipient_name, course_title, completion_date, issuer_name
        )

        records.append(
            CertificateRecord(
                recipient_name=recipient_name,
                course_title=course_title,
                completion_date=completion_date,
                issuer_name=issuer_name,
                instructor_name=instructor_name,
                credential_id=credential_id,
            )
        )

    if not records:
        raise CSVValidationError("Certificate CSV contains no data rows.")
    return records


def load_certificates_csv(source: Path | str | TextIO) -> list[CertificateRecord]:
    """Load certificate records from a Path, raw CSV string, or text stream."""
    return parse_certificates_csv_text(_read_text_from_source(source))


def parse_invoices_csv_text(csv_text: str) -> list[InvoiceRecord]:
    """Parse grouped/multi-line invoice CSV content into InvoiceRecord instances."""
    reader = _build_dict_reader(csv_text, INVOICE_REQUIRED_COLUMNS)
    grouped_meta: dict[str, dict[str, object]] = {}
    grouped_items: dict[str, list[InvoiceLineItem]] = {}

    for row_num, row in enumerate(reader, start=2):
        if all((v or "").strip() == "" for v in row.values()):
            continue

        invoice_number = _require_non_empty(row, "invoice_number", row_num)
        issue_date = _require_non_empty(row, "issue_date", row_num)
        due_date = _require_non_empty(row, "due_date", row_num)
        seller_name = _require_non_empty(row, "seller_name", row_num)
        seller_email = _require_non_empty(row, "seller_email", row_num)
        client_name = _require_non_empty(row, "client_name", row_num)
        client_email = _require_non_empty(row, "client_email", row_num)
        currency = _require_non_empty(row, "currency", row_num).upper()
        tax_rate = _parse_decimal(row.get("tax_rate"), "tax_rate", row_num, allow_zero=True)
        discount = _parse_decimal(row.get("discount"), "discount", row_num, allow_zero=True)

        item_description = _require_non_empty(row, "item_description", row_num)
        quantity = _parse_decimal(row.get("quantity"), "quantity", row_num, allow_zero=False)
        unit_price = _parse_decimal(row.get("unit_price"), "unit_price", row_num, allow_zero=True)

        meta = {
            "issue_date": issue_date,
            "due_date": due_date,
            "seller_name": seller_name,
            "seller_email": seller_email,
            "client_name": client_name,
            "client_email": client_email,
            "currency": currency,
            "tax_rate": tax_rate,
            "discount": discount,
        }

        if invoice_number not in grouped_meta:
            grouped_meta[invoice_number] = meta
            grouped_items[invoice_number] = []
        elif grouped_meta[invoice_number] != meta:
            raise CSVValidationError(
                f"Row {row_num}: invoice '{invoice_number}' has conflicting header metadata "
                "across line items."
            )

        grouped_items[invoice_number].append(
            InvoiceLineItem(
                description=item_description,
                quantity=quantity,
                unit_price=unit_price,
            )
        )

    if not grouped_meta:
        raise CSVValidationError("Invoice CSV contains no data rows.")

    invoices: list[InvoiceRecord] = []
    for invoice_number, meta in grouped_meta.items():
        invoices.append(
            InvoiceRecord(
                invoice_number=invoice_number,
                issue_date=str(meta["issue_date"]),
                due_date=str(meta["due_date"]),
                seller_name=str(meta["seller_name"]),
                seller_email=str(meta["seller_email"]),
                client_name=str(meta["client_name"]),
                client_email=str(meta["client_email"]),
                currency=str(meta["currency"]),
                tax_rate=meta["tax_rate"],  # type: ignore[arg-type]
                discount=meta["discount"],  # type: ignore[arg-type]
                line_items=tuple(grouped_items[invoice_number]),
            )
        )
    return invoices


def load_invoices_csv(source: Path | str | TextIO) -> list[InvoiceRecord]:
    """Load grouped invoice records from a Path, raw CSV string, or text stream."""
    return parse_invoices_csv_text(_read_text_from_source(source))
