"""Application configuration and color validation helpers."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

HEX_COLOR_RE = re.compile(r"^#?(?P<hex>[0-9a-fA-F]{6})$")


def normalize_hex_color(color: str) -> str:
    """Validate and normalize a 6-digit hex color string to `#RRGGBB`."""
    match = HEX_COLOR_RE.fullmatch(color.strip())
    if not match:
        raise ValueError(
            f"Invalid hex color '{color}'. Expected format '#RRGGBB' (e.g. '#1D4ED8')."
        )
    return f"#{match.group('hex').upper()}"


def hex_to_rgb(color: str) -> tuple[int, int, int]:
    """Convert a hex color string (`#RRGGBB`) to an `(R, G, B)` integer tuple."""
    normalized = normalize_hex_color(color)
    return (
        int(normalized[1:3], 16),
        int(normalized[3:5], 16),
        int(normalized[5:7], 16),
    )


@dataclass(frozen=True, slots=True)
class AppSettings:
    """Runtime settings loaded from environment variables or defaults."""

    default_out_dir: Path
    certificate_theme_color: str
    invoice_theme_color: str
    verify_base_url: str
    web_host: str
    web_port: int


def get_settings() -> AppSettings:
    """Load `.env` if present and return validated application settings."""
    load_dotenv(override=False)
    out_dir = Path(os.getenv("PDF_DOCGEN_OUT_DIR", "output"))
    cert_theme = normalize_hex_color(os.getenv("PDF_DOCGEN_CERT_THEME", "#1D4ED8"))
    invoice_theme = normalize_hex_color(os.getenv("PDF_DOCGEN_INVOICE_THEME", "#0F172A"))
    verify_base_url = os.getenv("PDF_DOCGEN_VERIFY_URL", "https://verify.example.com/doc").rstrip(
        "/"
    )
    web_host = os.getenv("PDF_DOCGEN_HOST", "127.0.0.1")
    web_port = int(os.getenv("PDF_DOCGEN_PORT", "8000"))

    return AppSettings(
        default_out_dir=out_dir,
        certificate_theme_color=cert_theme,
        invoice_theme_color=invoice_theme,
        verify_base_url=verify_base_url,
        web_host=web_host,
        web_port=web_port,
    )
