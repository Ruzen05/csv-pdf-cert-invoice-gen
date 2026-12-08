"""Unit and integration tests for CSV parsing, Decimal calculations, and PDF rendering."""

from __future__ import annotations

import io
import json
from decimal import Decimal
from pathlib import Path

import pytest
from pypdf import PdfReader

from pdf_docgen.models import InvoiceLineItem, InvoiceRecord
from pdf_docgen.services.csv_loader import (
    CSVValidationError,
    load_certificates_csv,
    load_invoices_csv,
    parse_certificates_csv_text,
    parse_invoices_csv_text,
)
from pdf_docgen.services.pdf_builder import (
    generate_certificates_batch,
    generate_invoices_batch,
    render_certificate_pdf,
    render_invoice_pdf,
    sanitize_filename,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
SAMPLES_DIR = REPO_ROOT / "samples"


def _extract_pdf_text(pdf_bytes: bytes) -> str:
    """Extract normalized whitespace text from all pages of a PDF byte payload."""
    assert pdf_bytes.startswith(b"%PDF-")
    reader = PdfReader(io.BytesIO(pdf_bytes))
    assert len(reader.pages) >= 1
    raw = "\n".join(page.extract_text() or "" for page in reader.pages)
    return " ".join(raw.split())


def test_load_sample_certificates_and_render_pdfs() -> None:
    """All sample certificates parse cleanly and render verifiable recipient/course text."""
    records = load_certificates_csv(SAMPLES_DIR / "certificates.csv")
    assert len(records) == 4
    assert records[0].recipient_name == "Ada Lovelace"
    assert records[0].credential_id == "CERT-2026-001"
    # Row 4 leaves credential_id empty, so a deterministic CERT-* ID must be generated.
    assert records[3].recipient_name == "Linus Torvalds"
    assert records[3].credential_id.startswith("CERT-")

    for record in records:
        pdf_bytes = render_certificate_pdf(record, theme_color="#1D4ED8")
        text = _extract_pdf_text(pdf_bytes)
        assert "CERTIFICATE OF COMPLETION" in text
        assert record.recipient_name in text
        assert record.course_title in text
        assert record.issuer_name in text
        assert record.instructor_name in text
        assert record.credential_id in text


def test_load_sample_invoices_decimal_totals_and_render_pdfs() -> None:
    """Grouped sample invoices compute exact Decimal totals and appear in rendered PDFs."""
    invoices = load_invoices_csv(SAMPLES_DIR / "invoices.csv")
    assert len(invoices) == 3

    inv1, inv2, inv3 = invoices
    assert inv1.invoice_number == "INV-2026-1001"
    assert len(inv1.line_items) == 2
    assert inv1.subtotal == Decimal("3200.00")
    assert inv1.discount_amount == Decimal("100.00")
    assert inv1.tax_amount == Decimal("255.75")
    assert inv1.total == Decimal("3355.75")

    assert inv2.invoice_number == "INV-2026-1002"
    assert inv2.subtotal == Decimal("1099.97")
    assert inv2.tax_amount == Decimal("71.50")
    assert inv2.total == Decimal("1171.47")

    assert inv3.invoice_number == "INV-2026-1003"
    assert inv3.currency == "EUR"
    assert inv3.subtotal == Decimal("1440.00")
    assert inv3.discount_amount == Decimal("50.00")
    assert inv3.tax_amount == Decimal("278.00")
    assert inv3.total == Decimal("1668.00")

    expected_rendered_totals = {
        "INV-2026-1001": "$3,355.75",
        "INV-2026-1002": "$1,171.47",
        "INV-2026-1003": "EUR 1,668.00",
    }

    for invoice in invoices:
        pdf_bytes = render_invoice_pdf(invoice, theme_color="#0F172A")
        text = _extract_pdf_text(pdf_bytes)
        assert invoice.invoice_number in text
        assert invoice.seller_name in text
        assert invoice.client_name in text
        assert expected_rendered_totals[invoice.invoice_number] in text
        for item in invoice.line_items:
            assert item.description in text


def test_decimal_precision_no_float_drift() -> None:
    """Ensure classic binary floating-point pitfalls (0.1 + 0.2, half-up cents) are exact."""
    invoice = InvoiceRecord(
        invoice_number="INV-DEC-001",
        issue_date="2026-12-01",
        due_date="2026-12-15",
        seller_name="Precision Accounting",
        seller_email="ar@precision.test",
        client_name="Decimal Client",
        client_email="ap@decimal.test",
        currency="USD",
        tax_rate=Decimal("10.00"),
        discount=Decimal("0.00"),
        line_items=(
            InvoiceLineItem("Item A", Decimal("1"), Decimal("0.10")),
            InvoiceLineItem("Item B", Decimal("1"), Decimal("0.20")),
            InvoiceLineItem("Half-up check", Decimal("1"), Decimal("10.05")),
        ),
    )
    assert invoice.subtotal == Decimal("10.35")
    # 10.35 * 10% = 1.035 -> ROUND_HALF_UP => 1.04
    assert invoice.tax_amount == Decimal("1.04")
    assert invoice.total == Decimal("11.39")


def test_batch_generation_writes_pdfs_and_manifest(tmp_path: Path) -> None:
    """Batch helpers write PDFs and valid manifest.json metadata to disk."""
    certs = load_certificates_csv(SAMPLES_DIR / "certificates.csv")
    cert_dir = tmp_path / "certs"
    cert_batch = generate_certificates_batch(certs, out_dir=cert_dir, theme_color="#2563EB")

    assert cert_batch.count == 4
    cert_manifest = json.loads((cert_dir / "manifest.json").read_text(encoding="utf-8"))
    assert cert_manifest["count"] == 4
    assert cert_manifest["theme_color"] == "#2563EB"
    for doc in cert_manifest["documents"]:
        pdf_path = cert_dir / doc["filename"]
        assert pdf_path.exists()
        assert pdf_path.read_bytes().startswith(b"%PDF-")

    invoices = load_invoices_csv(SAMPLES_DIR / "invoices.csv")
    inv_dir = tmp_path / "invoices"
    inv_batch = generate_invoices_batch(invoices, out_dir=inv_dir, theme_color="#0F172A")

    assert inv_batch.count == 3
    inv_manifest = json.loads((inv_dir / "manifest.json").read_text(encoding="utf-8"))
    assert inv_manifest["count"] == 3
    assert inv_manifest["documents"][0]["total"] == "3355.75"
    for doc in inv_manifest["documents"]:
        assert (inv_dir / doc["filename"]).exists()


def test_sanitize_filename_prevents_traversal_and_special_chars() -> None:
    """Filename sanitizer normalizes unicode and strips traversal/special characters."""
    assert sanitize_filename("../../etc/passwd") == "etc_passwd"
    assert sanitize_filename("José Álvarez — PhD!") == "Jose_Alvarez_PhD"
    assert sanitize_filename("   ...---   ", fallback="doc") == "doc"


def test_csv_validation_errors() -> None:
    """Invalid CSV headers, conflicting invoice rows, and bad decimals raise CSVValidationError."""
    with pytest.raises(CSVValidationError, match="missing required column"):
        parse_certificates_csv_text("recipient_name,course_title\nAda,Math\n")

    with pytest.raises(CSVValidationError, match="must be greater than zero"):
        parse_invoices_csv_text(
            "invoice_number,issue_date,due_date,seller_name,seller_email,client_name,"
            "client_email,currency,tax_rate,discount,item_description,quantity,unit_price\n"
            "INV-1,2026-01-01,2026-01-10,S,s@x.io,C,c@x.io,USD,5,0,Item,0,10.00\n"
        )

    with pytest.raises(CSVValidationError, match="conflicting header metadata"):
        parse_invoices_csv_text(
            "invoice_number,issue_date,due_date,seller_name,seller_email,client_name,"
            "client_email,currency,tax_rate,discount,item_description,quantity,unit_price\n"
            "INV-1,2026-01-01,2026-01-10,S,s@x.io,Client A,c@x.io,USD,5,0,Item 1,1,10.00\n"
            "INV-1,2026-01-01,2026-01-10,S,s@x.io,Client B,c@x.io,USD,5,0,Item 2,1,20.00\n"
        )
