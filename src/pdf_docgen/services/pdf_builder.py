"""FPDF2 + QR Code PDF rendering engine and batch/ZIP generators."""

from __future__ import annotations

import hashlib
import io
import json
import re
import unicodedata
import zipfile
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import qrcode
from fpdf import FPDF

from pdf_docgen.config import hex_to_rgb, normalize_hex_color
from pdf_docgen.models import (
    BatchResult,
    CertificateRecord,
    GeneratedDocSummary,
    InvoiceRecord,
    quantize_money,
)

DEFAULT_CERT_THEME = "#1D4ED8"
DEFAULT_INVOICE_THEME = "#0F172A"
DEFAULT_VERIFY_BASE_URL = "https://verify.example.com/doc"

_FILENAME_DISALLOWED_RE = re.compile(r"[^A-Za-z0-9._-]+")
_REPEATED_SEPARATOR_RE = re.compile(r"[_-]{2,}")

_UNICODE_REPLACEMENTS = str.maketrans(
    {
        "\u2013": "-",
        "\u2014": "-",
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2022": "*",
        "\u00a0": " ",
    }
)

_CURRENCY_PREFIXES: dict[str, str] = {
    "USD": "$",
    "GBP": "\u00a3",  # Latin-1 £
    "CAD": "CA$",
    "AUD": "A$",
    "EUR": "EUR ",
    "INR": "INR ",
    "JPY": "JPY ",
}


def sanitize_filename(name: str, fallback: str = "document", max_length: int = 80) -> str:
    """Sanitize an arbitrary string into a safe cross-platform filename stem."""
    normalized = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    cleaned = normalized.strip().replace(" ", "_")
    cleaned = _FILENAME_DISALLOWED_RE.sub("_", cleaned)
    cleaned = _REPEATED_SEPARATOR_RE.sub("_", cleaned)
    cleaned = cleaned.strip("._-")
    if not cleaned:
        return fallback
    if len(cleaned) > max_length:
        cleaned = cleaned[:max_length].rstrip("._-")
    return cleaned or fallback


def _pdf_safe_text(text: str) -> str:
    """Normalize text for built-in PDF core fonts (Latin-1 safe)."""
    replaced = text.translate(_UNICODE_REPLACEMENTS)
    return replaced.encode("latin-1", errors="replace").decode("latin-1")


def format_currency(amount: Decimal, currency: str) -> str:
    """Format a Decimal monetary amount with its currency symbol or ISO code."""
    quantized = quantize_money(amount)
    code = currency.strip().upper()
    prefix = _CURRENCY_PREFIXES.get(code, f"{code} ")
    return f"{prefix}{quantized:,.2f}"


def _make_qr_png_bytes(payload: str, fill_rgb: tuple[int, int, int]) -> bytes:
    """Generate an in-memory PNG QR code image for embedding in a PDF."""
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=2,
    )
    qr.add_data(payload)
    qr.make(fit=True)
    img = qr.make_image(fill_color=fill_rgb, back_color=(255, 255, 255))
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    return buffer.getvalue()


def _lighten_rgb(rgb: tuple[int, int, int], factor: float = 0.90) -> tuple[int, int, int]:
    """Blend an RGB color toward white for subtle card backgrounds."""
    return tuple(int(channel + (255 - channel) * factor) for channel in rgb)  # type: ignore[return-value]


def _fit_font_size(
    pdf: FPDF,
    text: str,
    family: str,
    style: str,
    max_width_mm: float,
    start_size: int,
    min_size: int = 12,
) -> int:
    """Select the largest font size within `[min_size, start_size]` fitting `max_width_mm`."""
    size = start_size
    while size > min_size:
        pdf.set_font(family, style, size)
        if pdf.get_string_width(text) <= max_width_mm:
            return size
        size -= 1
    return min_size


def render_certificate_pdf(
    record: CertificateRecord,
    theme_color: str = DEFAULT_CERT_THEME,
    verify_base_url: str = DEFAULT_VERIFY_BASE_URL,
) -> bytes:
    """Render a styled landscape A4 completion certificate PDF with QR verification."""
    normalized_theme = normalize_hex_color(theme_color)
    primary = hex_to_rgb(normalized_theme)
    tint = _lighten_rgb(primary, factor=0.93)
    accent_gold = (180, 134, 42)
    slate_dark = (30, 41, 59)
    slate_muted = (100, 116, 139)

    pdf = FPDF(orientation="L", unit="mm", format="A4")
    pdf.set_auto_page_break(False)
    pdf.add_page()
    page_w, page_h = 297.0, 210.0

    # Soft tinted canvas backdrop inside the outer margin
    pdf.set_fill_color(*tint)
    pdf.rect(10.0, 10.0, page_w - 20.0, page_h - 20.0, style="F")

    # Inner crisp white panel
    pdf.set_fill_color(255, 255, 255)
    pdf.rect(16.0, 16.0, page_w - 32.0, page_h - 32.0, style="F")

    # Double-border frame (outer theme border + inner gold trim)
    pdf.set_draw_color(*primary)
    pdf.set_line_width(1.6)
    pdf.rect(10.0, 10.0, page_w - 20.0, page_h - 20.0, style="D")

    pdf.set_draw_color(*accent_gold)
    pdf.set_line_width(0.55)
    pdf.rect(14.5, 14.5, page_w - 29.0, page_h - 29.0, style="D")

    # Top accent ribbon
    pdf.set_fill_color(*primary)
    pdf.rect(86.0, 14.5, page_w - 172.0, 3.2, style="F")

    # Issuer eyebrow
    pdf.set_xy(24.0, 27.0)
    pdf.set_font("Helvetica", "B", 11)
    pdf.set_text_color(*slate_muted)
    pdf.cell(
        page_w - 48.0,
        7.0,
        _pdf_safe_text(record.issuer_name.upper()),
        align="C",
        new_x="LMARGIN",
        new_y="NEXT",
    )

    # Main title
    pdf.set_xy(24.0, 36.0)
    pdf.set_font("Helvetica", "B", 27)
    pdf.set_text_color(*primary)
    pdf.cell(
        page_w - 48.0,
        13.0,
        "CERTIFICATE OF COMPLETION",
        align="C",
        new_x="LMARGIN",
        new_y="NEXT",
    )

    # Decorative gold divider under heading
    pdf.set_draw_color(*accent_gold)
    pdf.set_line_width(0.8)
    pdf.line(108.0, 52.5, page_w - 108.0, 52.5)

    # Lead-in text
    pdf.set_xy(24.0, 60.0)
    pdf.set_font("Times", "I", 14)
    pdf.set_text_color(*slate_muted)
    pdf.cell(
        page_w - 48.0,
        8.0,
        "This is to proudly certify that",
        align="C",
        new_x="LMARGIN",
        new_y="NEXT",
    )

    # Recipient name (dynamically sized for long names)
    safe_recipient = _pdf_safe_text(record.recipient_name)
    name_size = _fit_font_size(pdf, safe_recipient, "Times", "B", 230.0, start_size=32, min_size=18)
    pdf.set_xy(24.0, 72.0)
    pdf.set_font("Times", "B", name_size)
    pdf.set_text_color(*slate_dark)
    pdf.cell(
        page_w - 48.0,
        16.0,
        safe_recipient,
        align="C",
        new_x="LMARGIN",
        new_y="NEXT",
    )

    # Underline beneath recipient name
    pdf.set_draw_color(203, 213, 225)
    pdf.set_line_width(0.4)
    pdf.line(58.0, 91.0, page_w - 58.0, 91.0)

    # Completion statement
    pdf.set_xy(24.0, 97.0)
    pdf.set_font("Helvetica", "", 12)
    pdf.set_text_color(*slate_muted)
    pdf.cell(
        page_w - 48.0,
        7.0,
        "has successfully completed all requirements for the course",
        align="C",
        new_x="LMARGIN",
        new_y="NEXT",
    )

    # Course title
    pdf.set_xy(34.0, 108.0)
    pdf.set_font("Helvetica", "B", 18)
    pdf.set_text_color(*primary)
    pdf.multi_cell(
        page_w - 68.0,
        9.0,
        _pdf_safe_text(record.course_title),
        align="C",
    )

    # Completion date pill
    pdf.set_xy(24.0, 130.0)
    pdf.set_font("Helvetica", "", 11)
    pdf.set_text_color(*slate_dark)
    pdf.cell(
        page_w - 48.0,
        7.0,
        _pdf_safe_text(f"Completed on {record.completion_date}"),
        align="C",
        new_x="LMARGIN",
        new_y="NEXT",
    )

    # Bottom signatory & verification layout
    sig_y = 166.0
    pdf.set_draw_color(*slate_dark)
    pdf.set_line_width(0.45)

    # Signatory 1: Instructor
    pdf.line(30.0, sig_y, 96.0, sig_y)
    pdf.set_xy(30.0, sig_y + 2.0)
    pdf.set_font("Helvetica", "B", 10)
    pdf.set_text_color(*slate_dark)
    pdf.cell(66.0, 5.5, _pdf_safe_text(record.instructor_name), align="C")
    pdf.set_xy(30.0, sig_y + 7.5)
    pdf.set_font("Helvetica", "", 8.5)
    pdf.set_text_color(*slate_muted)
    pdf.cell(66.0, 4.5, "Lead Instructor", align="C")

    # Signatory 2: Issuer
    pdf.line(112.0, sig_y, 178.0, sig_y)
    pdf.set_xy(112.0, sig_y + 2.0)
    pdf.set_font("Helvetica", "B", 10)
    pdf.set_text_color(*slate_dark)
    pdf.cell(66.0, 5.5, _pdf_safe_text(record.issuer_name), align="C")
    pdf.set_xy(112.0, sig_y + 7.5)
    pdf.set_font("Helvetica", "", 8.5)
    pdf.set_text_color(*slate_muted)
    pdf.cell(66.0, 4.5, "Authorized Issuer", align="C")

    # Verification QR card (bottom right)
    card_x, card_y, card_w, card_h = 204.0, 144.0, 68.0, 41.0
    pdf.set_fill_color(*tint)
    pdf.set_draw_color(*primary)
    pdf.set_line_width(0.4)
    pdf.rect(card_x, card_y, card_w, card_h, style="DF")

    verify_url = f"{verify_base_url.rstrip('/')}/certificate/{record.credential_id}"
    qr_bytes = _make_qr_png_bytes(verify_url, primary)
    pdf.image(io.BytesIO(qr_bytes), x=card_x + 3.5, y=card_y + 4.0, w=26.0, h=26.0)

    pdf.set_xy(card_x + 31.5, card_y + 6.0)
    pdf.set_font("Helvetica", "B", 8)
    pdf.set_text_color(*primary)
    pdf.cell(34.0, 4.5, "VERIFICATION ID")

    pdf.set_xy(card_x + 31.5, card_y + 11.5)
    pdf.set_font("Courier", "B", 8.5)
    pdf.set_text_color(*slate_dark)
    pdf.multi_cell(34.0, 4.5, _pdf_safe_text(record.credential_id))

    pdf.set_xy(card_x + 3.5, card_y + 32.5)
    pdf.set_font("Helvetica", "", 7)
    pdf.set_text_color(*slate_muted)
    pdf.cell(61.0, 4.0, "Scan QR to verify credential authenticity", align="C")

    return bytes(pdf.output())


def _draw_invoice_table_header(
    pdf: FPDF,
    margin_x: float,
    primary: tuple[int, int, int],
) -> None:
    """Draw the styled invoice line-item table header row."""
    pdf.set_xy(margin_x, pdf.get_y())
    pdf.set_fill_color(*primary)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 9.5)
    pdf.cell(92.0, 9.0, "  ITEM DESCRIPTION", align="L", fill=True)
    pdf.cell(22.0, 9.0, "QTY", align="R", fill=True)
    pdf.cell(34.0, 9.0, "UNIT PRICE", align="R", fill=True)
    pdf.cell(34.0, 9.0, "LINE TOTAL  ", align="R", fill=True, new_x="LMARGIN", new_y="NEXT")


def render_invoice_pdf(
    invoice: InvoiceRecord,
    theme_color: str = DEFAULT_INVOICE_THEME,
    verify_base_url: str = DEFAULT_VERIFY_BASE_URL,
) -> bytes:
    """Render a styled portrait A4 invoice PDF with Decimal totals and QR reference."""
    normalized_theme = normalize_hex_color(theme_color)
    primary = hex_to_rgb(normalized_theme)
    tint = _lighten_rgb(primary, factor=0.94)
    slate_dark = (15, 23, 42)
    slate_muted = (100, 116, 139)
    border_gray = (203, 213, 225)
    margin_x = 14.0
    content_w = 182.0  # 210mm - 2 * 14mm

    pdf = FPDF(orientation="P", unit="mm", format="A4")
    pdf.set_margins(margin_x, 14.0, margin_x)
    pdf.set_auto_page_break(auto=True, margin=18.0)
    pdf.add_page()

    # Top header banner
    pdf.set_fill_color(*primary)
    pdf.rect(0.0, 0.0, 210.0, 42.0, style="F")

    pdf.set_xy(margin_x, 10.0)
    pdf.set_font("Helvetica", "B", 24)
    pdf.set_text_color(255, 255, 255)
    pdf.cell(95.0, 11.0, "INVOICE")

    pdf.set_xy(margin_x, 22.5)
    pdf.set_font("Helvetica", "", 10.5)
    pdf.set_text_color(226, 232, 240)
    pdf.cell(95.0, 6.0, _pdf_safe_text(invoice.seller_name))

    # Invoice metadata on right side of banner
    pdf.set_xy(116.0, 9.5)
    pdf.set_font("Helvetica", "B", 11)
    pdf.set_text_color(255, 255, 255)
    pdf.cell(80.0, 6.5, _pdf_safe_text(f"#{invoice.invoice_number}"), align="R")

    pdf.set_xy(116.0, 17.5)
    pdf.set_font("Helvetica", "", 9.5)
    pdf.set_text_color(226, 232, 240)
    pdf.cell(80.0, 5.5, _pdf_safe_text(f"Issue Date: {invoice.issue_date}"), align="R")

    pdf.set_xy(116.0, 23.5)
    pdf.cell(80.0, 5.5, _pdf_safe_text(f"Due Date: {invoice.due_date}"), align="R")

    pdf.set_xy(116.0, 29.5)
    pdf.cell(80.0, 5.5, _pdf_safe_text(f"Currency: {invoice.currency}"), align="R")

    # Seller & Client address cards
    card_y = 50.0
    card_h = 30.0
    card_w = 88.0

    pdf.set_fill_color(*tint)
    pdf.set_draw_color(*border_gray)
    pdf.set_line_width(0.35)
    pdf.rect(margin_x, card_y, card_w, card_h, style="DF")
    pdf.rect(margin_x + card_w + 6.0, card_y, card_w, card_h, style="DF")

    # FROM block
    pdf.set_xy(margin_x + 4.0, card_y + 4.0)
    pdf.set_font("Helvetica", "B", 8.5)
    pdf.set_text_color(*primary)
    pdf.cell(card_w - 8.0, 5.0, "FROM")
    pdf.set_xy(margin_x + 4.0, card_y + 10.0)
    pdf.set_font("Helvetica", "B", 10.5)
    pdf.set_text_color(*slate_dark)
    pdf.cell(card_w - 8.0, 5.5, _pdf_safe_text(invoice.seller_name))
    pdf.set_xy(margin_x + 4.0, card_y + 16.5)
    pdf.set_font("Helvetica", "", 9.5)
    pdf.set_text_color(*slate_muted)
    pdf.cell(card_w - 8.0, 5.5, _pdf_safe_text(invoice.seller_email))

    # BILL TO block
    client_x = margin_x + card_w + 10.0
    pdf.set_xy(client_x, card_y + 4.0)
    pdf.set_font("Helvetica", "B", 8.5)
    pdf.set_text_color(*primary)
    pdf.cell(card_w - 8.0, 5.0, "BILL TO")
    pdf.set_xy(client_x, card_y + 10.0)
    pdf.set_font("Helvetica", "B", 10.5)
    pdf.set_text_color(*slate_dark)
    pdf.cell(card_w - 8.0, 5.5, _pdf_safe_text(invoice.client_name))
    pdf.set_xy(client_x, card_y + 16.5)
    pdf.set_font("Helvetica", "", 9.5)
    pdf.set_text_color(*slate_muted)
    pdf.cell(card_w - 8.0, 5.5, _pdf_safe_text(invoice.client_email))

    # Line items table
    pdf.set_y(card_y + card_h + 10.0)
    _draw_invoice_table_header(pdf, margin_x, primary)

    for idx, item in enumerate(invoice.line_items):
        # Measure height required for potentially multi-line item description
        pdf.set_font("Helvetica", "", 9.5)
        desc_text = _pdf_safe_text(item.description)
        lines = pdf.multi_cell(88.0, 5.5, desc_text, dry_run=True, output="LINES")
        row_h = max(9.0, len(lines) * 5.5 + 3.5)

        if pdf.get_y() + row_h > 250.0:
            pdf.add_page()
            _draw_invoice_table_header(pdf, margin_x, primary)

        row_y = pdf.get_y()
        fill_color = (248, 250, 252) if idx % 2 == 1 else (255, 255, 255)
        pdf.set_fill_color(*fill_color)
        pdf.set_draw_color(*border_gray)
        pdf.rect(margin_x, row_y, content_w, row_h, style="DF")

        pdf.set_text_color(*slate_dark)
        pdf.set_xy(margin_x + 2.0, row_y + 1.8)
        pdf.multi_cell(88.0, 5.5, desc_text, align="L")

        pdf.set_xy(margin_x + 92.0, row_y + 1.8)
        pdf.cell(22.0, 5.5, str(item.quantity), align="R")
        pdf.cell(34.0, 5.5, format_currency(item.unit_price, invoice.currency), align="R")
        pdf.set_font("Helvetica", "B", 9.5)
        pdf.cell(32.0, 5.5, format_currency(item.line_total, invoice.currency), align="R")

        pdf.set_y(row_y + row_h)

    # Ensure enough room for totals + payment terms + QR block
    if pdf.get_y() + 72.0 > 280.0:
        pdf.add_page()

    summary_y = pdf.get_y() + 8.0

    # Left side: Payment terms + QR code card
    pdf.set_xy(margin_x, summary_y)
    pdf.set_font("Helvetica", "B", 9.5)
    pdf.set_text_color(*primary)
    pdf.cell(92.0, 6.0, "PAYMENT TERMS & REFERENCE")

    pdf.set_xy(margin_x, summary_y + 7.0)
    pdf.set_font("Helvetica", "", 8.8)
    pdf.set_text_color(*slate_muted)
    terms_text = (
        f"Payment is due by {invoice.due_date}. Please reference invoice "
        f"{invoice.invoice_number} on wire or ACH remittances. Inquiries: {invoice.seller_email}."
    )
    pdf.multi_cell(92.0, 4.8, _pdf_safe_text(terms_text))

    qr_y = summary_y + 26.0
    qr_payload = (
        f"{verify_base_url.rstrip('/')}/invoice/{invoice.invoice_number}"
        f"?total={invoice.total:.2f}&currency={invoice.currency}"
    )
    qr_bytes = _make_qr_png_bytes(qr_payload, primary)
    pdf.image(io.BytesIO(qr_bytes), x=margin_x, y=qr_y, w=24.0, h=24.0)

    pdf.set_xy(margin_x + 27.0, qr_y + 4.0)
    pdf.set_font("Helvetica", "B", 8.5)
    pdf.set_text_color(*slate_dark)
    pdf.cell(65.0, 5.0, _pdf_safe_text(f"Ref: {invoice.invoice_number}"))
    pdf.set_xy(margin_x + 27.0, qr_y + 10.0)
    pdf.set_font("Helvetica", "", 8)
    pdf.set_text_color(*slate_muted)
    pdf.multi_cell(65.0, 4.3, "Scan QR code for machine-readable invoice verification payload.")

    # Right side: Financial breakdown card
    totals_x = margin_x + 102.0
    totals_w = 80.0
    pdf.set_fill_color(*tint)
    pdf.set_draw_color(*border_gray)
    pdf.rect(totals_x, summary_y, totals_w, 34.0, style="DF")

    rows: list[tuple[str, str]] = [
        ("Subtotal", format_currency(invoice.subtotal, invoice.currency)),
        (
            "Discount",
            f"-{format_currency(invoice.discount_amount, invoice.currency)}"
            if invoice.discount_amount > Decimal("0.00")
            else format_currency(Decimal("0.00"), invoice.currency),
        ),
        (
            f"Tax ({invoice.tax_rate}%)",
            format_currency(invoice.tax_amount, invoice.currency),
        ),
    ]

    row_cursor = summary_y + 4.0
    for label, formatted_value in rows:
        pdf.set_xy(totals_x + 4.0, row_cursor)
        pdf.set_font("Helvetica", "", 9.5)
        pdf.set_text_color(*slate_muted)
        pdf.cell(38.0, 7.0, _pdf_safe_text(label), align="L")
        pdf.set_font("Helvetica", "B", 9.5)
        pdf.set_text_color(*slate_dark)
        pdf.cell(34.0, 7.0, _pdf_safe_text(formatted_value), align="R")
        row_cursor += 9.0

    # Highlighted total due banner
    total_banner_y = summary_y + 34.0
    pdf.set_fill_color(*primary)
    pdf.rect(totals_x, total_banner_y, totals_w, 12.0, style="F")
    pdf.set_xy(totals_x + 4.0, total_banner_y + 2.5)
    pdf.set_font("Helvetica", "B", 11)
    pdf.set_text_color(255, 255, 255)
    pdf.cell(34.0, 7.0, "TOTAL DUE", align="L")
    pdf.cell(38.0, 7.0, _pdf_safe_text(format_currency(invoice.total, invoice.currency)), align="R")

    return bytes(pdf.output())


def _unique_pdf_filename(stem: str, used_names: set[str]) -> str:
    """Return a unique `.pdf` filename inside a batch, avoiding collisions."""
    candidate = f"{stem}.pdf"
    counter = 2
    while candidate in used_names:
        candidate = f"{stem}_{counter}.pdf"
        counter += 1
    used_names.add(candidate)
    return candidate


def _render_certificates_payloads(
    records: list[CertificateRecord],
    theme_color: str,
    verify_base_url: str,
) -> list[tuple[GeneratedDocSummary, bytes]]:
    """Render all certificate PDFs in memory and return summaries paired with bytes."""
    normalized_theme = normalize_hex_color(theme_color)
    used_names: set[str] = set()
    rendered: list[tuple[GeneratedDocSummary, bytes]] = []

    for record in records:
        stem = (
            f"{sanitize_filename(record.recipient_name)}_{sanitize_filename(record.credential_id)}"
        )
        filename = _unique_pdf_filename(stem, used_names)
        pdf_bytes = render_certificate_pdf(
            record,
            theme_color=normalized_theme,
            verify_base_url=verify_base_url,
        )
        digest = hashlib.sha256(pdf_bytes).hexdigest()
        summary = GeneratedDocSummary(
            document_type="certificate",
            identifier=record.credential_id,
            recipient_or_client=record.recipient_name,
            filename=filename,
            file_size_bytes=len(pdf_bytes),
            sha256=digest,
        )
        rendered.append((summary, pdf_bytes))
    return rendered


def _render_invoices_payloads(
    invoices: list[InvoiceRecord],
    theme_color: str,
    verify_base_url: str,
) -> list[tuple[GeneratedDocSummary, bytes]]:
    """Render all invoice PDFs in memory and return summaries paired with bytes."""
    normalized_theme = normalize_hex_color(theme_color)
    used_names: set[str] = set()
    rendered: list[tuple[GeneratedDocSummary, bytes]] = []

    for invoice in invoices:
        stem = (
            f"{sanitize_filename(invoice.invoice_number)}_{sanitize_filename(invoice.client_name)}"
        )
        filename = _unique_pdf_filename(stem, used_names)
        pdf_bytes = render_invoice_pdf(
            invoice,
            theme_color=normalized_theme,
            verify_base_url=verify_base_url,
        )
        digest = hashlib.sha256(pdf_bytes).hexdigest()
        summary = GeneratedDocSummary(
            document_type="invoice",
            identifier=invoice.invoice_number,
            recipient_or_client=invoice.client_name,
            filename=filename,
            file_size_bytes=len(pdf_bytes),
            sha256=digest,
            total=f"{invoice.total:.2f}",
            currency=invoice.currency,
        )
        rendered.append((summary, pdf_bytes))
    return rendered


def _write_batch_to_disk(
    document_type: str,
    rendered: list[tuple[GeneratedDocSummary, bytes]],
    out_dir: Path,
    theme_color: str,
) -> BatchResult:
    """Persist rendered PDFs and manifest.json to `out_dir`."""
    out_dir.mkdir(parents=True, exist_ok=True)
    for summary, pdf_bytes in rendered:
        (out_dir / summary.filename).write_bytes(pdf_bytes)

    manifest_path = out_dir / "manifest.json"
    result = BatchResult(
        document_type=document_type,  # type: ignore[arg-type]
        count=len(rendered),
        output_dir=str(out_dir.resolve()),
        manifest_path=str(manifest_path.resolve()),
        theme_color=normalize_hex_color(theme_color),
        generated_at=datetime.now(UTC).isoformat(),
        documents=tuple(summary for summary, _ in rendered),
    )
    manifest_path.write_text(json.dumps(result.to_dict(), indent=2), encoding="utf-8")
    return result


def generate_certificates_batch(
    records: list[CertificateRecord],
    out_dir: Path,
    theme_color: str = DEFAULT_CERT_THEME,
    verify_base_url: str = DEFAULT_VERIFY_BASE_URL,
) -> BatchResult:
    """Generate personalized certificate PDFs and manifest.json in `out_dir`."""
    rendered = _render_certificates_payloads(records, theme_color, verify_base_url)
    return _write_batch_to_disk("certificate", rendered, out_dir, theme_color)


def generate_invoices_batch(
    invoices: list[InvoiceRecord],
    out_dir: Path,
    theme_color: str = DEFAULT_INVOICE_THEME,
    verify_base_url: str = DEFAULT_VERIFY_BASE_URL,
) -> BatchResult:
    """Generate personalized invoice PDFs and manifest.json in `out_dir`."""
    rendered = _render_invoices_payloads(invoices, theme_color, verify_base_url)
    return _write_batch_to_disk("invoice", rendered, out_dir, theme_color)


def _package_zip_archive(
    document_type: str,
    rendered: list[tuple[GeneratedDocSummary, bytes]],
    theme_color: str,
) -> tuple[bytes, BatchResult]:
    """Create an in-memory ZIP archive containing all PDFs and manifest.json."""
    result = BatchResult(
        document_type=document_type,  # type: ignore[arg-type]
        count=len(rendered),
        output_dir="zip://archive",
        manifest_path="manifest.json",
        theme_color=normalize_hex_color(theme_color),
        generated_at=datetime.now(UTC).isoformat(),
        documents=tuple(summary for summary, _ in rendered),
    )

    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, mode="w", compression=zipfile.ZIP_DEFLATED) as archive:
        for summary, pdf_bytes in rendered:
            archive.writestr(summary.filename, pdf_bytes)
        archive.writestr("manifest.json", json.dumps(result.to_dict(), indent=2))

    return zip_buffer.getvalue(), result


def build_certificates_zip(
    records: list[CertificateRecord],
    theme_color: str = DEFAULT_CERT_THEME,
    verify_base_url: str = DEFAULT_VERIFY_BASE_URL,
) -> tuple[bytes, BatchResult]:
    """Render certificates and package PDFs + manifest.json into an in-memory ZIP."""
    rendered = _render_certificates_payloads(records, theme_color, verify_base_url)
    return _package_zip_archive("certificate", rendered, theme_color)


def build_invoices_zip(
    invoices: list[InvoiceRecord],
    theme_color: str = DEFAULT_INVOICE_THEME,
    verify_base_url: str = DEFAULT_VERIFY_BASE_URL,
) -> tuple[bytes, BatchResult]:
    """Render invoices and package PDFs + manifest.json into an in-memory ZIP."""
    rendered = _render_invoices_payloads(invoices, theme_color, verify_base_url)
    return _package_zip_archive("invoice", rendered, theme_color)
