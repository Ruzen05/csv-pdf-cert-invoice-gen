"""Integration tests for the FastAPI studio endpoints and Typer CLI."""

from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient
from pypdf import PdfReader
from typer.testing import CliRunner

from pdf_docgen.cli import app as cli_app
from pdf_docgen.web import app as web_app

REPO_ROOT = Path(__file__).resolve().parent.parent
SAMPLES_DIR = REPO_ROOT / "samples"

client = TestClient(web_app)
runner = CliRunner()


def test_web_health_and_studio_index() -> None:
    """Health endpoint returns ok JSON and root serves dark-mode studio HTML."""
    health_res = client.get("/health")
    assert health_res.status_code == 200
    payload = health_res.json()
    assert payload["status"] == "ok"
    assert payload["service"] == "pdf-docgen"

    index_res = client.get("/")
    assert index_res.status_code == 200
    assert "CSV-to-PDF Studio" in index_res.text
    assert "/api/certificates" in index_res.text
    assert "/api/invoices" in index_res.text


def test_web_certificates_endpoint_returns_valid_zip() -> None:
    """POST /api/certificates returns a ZIP archive with valid personalized PDFs + manifest."""
    csv_bytes = (SAMPLES_DIR / "certificates.csv").read_bytes()
    response = client.post(
        "/api/certificates",
        files={"file": ("certificates.csv", csv_bytes, "text/csv")},
        data={"theme_color": "#1D4ED8"},
    )
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/zip"
    assert response.headers["x-document-count"] == "4"

    with zipfile.ZipFile(io.BytesIO(response.content), "r") as archive:
        names = archive.namelist()
        assert "manifest.json" in names
        pdf_names = [name for name in names if name.endswith(".pdf")]
        assert len(pdf_names) == 4

        manifest = json.loads(archive.read("manifest.json").decode("utf-8"))
        assert manifest["count"] == 4

        ada_pdf_name = next(name for name in pdf_names if "Ada_Lovelace" in name)
        ada_pdf_bytes = archive.read(ada_pdf_name)
        assert ada_pdf_bytes.startswith(b"%PDF-")
        extracted = " ".join(
            (page.extract_text() or "") for page in PdfReader(io.BytesIO(ada_pdf_bytes)).pages
        )
        assert "Ada Lovelace" in extracted
        assert "Distributed Systems Architecture" in extracted


def test_web_invoices_endpoint_returns_valid_zip() -> None:
    """POST /api/invoices returns a ZIP archive with valid grouped invoice PDFs + manifest."""
    csv_bytes = (SAMPLES_DIR / "invoices.csv").read_bytes()
    response = client.post(
        "/api/invoices",
        files={"file": ("invoices.csv", csv_bytes, "text/csv")},
        data={"theme_color": "#0F172A"},
    )
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/zip"
    assert response.headers["x-document-count"] == "3"

    with zipfile.ZipFile(io.BytesIO(response.content), "r") as archive:
        names = archive.namelist()
        assert "manifest.json" in names
        pdf_names = [name for name in names if name.endswith(".pdf")]
        assert len(pdf_names) == 3

        inv_1001_name = next(name for name in pdf_names if "INV-2026-1001" in name)
        inv_bytes = archive.read(inv_1001_name)
        assert inv_bytes.startswith(b"%PDF-")
        extracted = " ".join(
            (page.extract_text() or "") for page in PdfReader(io.BytesIO(inv_bytes)).pages
        )
        assert "INV-2026-1001" in extracted
        assert "$3,355.75" in extracted


def test_web_endpoints_reject_invalid_inputs() -> None:
    """Invalid hex theme colors and malformed CSV uploads return structured HTTP errors."""
    csv_bytes = (SAMPLES_DIR / "certificates.csv").read_bytes()
    bad_color = client.post(
        "/api/certificates",
        files={"file": ("certificates.csv", csv_bytes, "text/csv")},
        data={"theme_color": "not-a-color"},
    )
    assert bad_color.status_code == 400

    bad_csv = client.post(
        "/api/invoices",
        files={"file": ("bad.csv", b"col1,col2\n1,2\n", "text/csv")},
        data={"theme_color": "#0F172A"},
    )
    assert bad_csv.status_code == 422


def test_cli_help_and_commands(tmp_path: Path) -> None:
    """Typer CLI help, certificates, invoices, and error paths behave as expected."""
    help_res = runner.invoke(cli_app, ["--help"])
    assert help_res.exit_code == 0
    assert "certificates" in help_res.stdout
    assert "invoices" in help_res.stdout
    assert "serve" in help_res.stdout

    cert_out = tmp_path / "cli_certs"
    cert_res = runner.invoke(
        cli_app,
        [
            "certificates",
            str(SAMPLES_DIR / "certificates.csv"),
            "--out-dir",
            str(cert_out),
            "--theme",
            "#1D4ED8",
        ],
    )
    assert cert_res.exit_code == 0
    assert (cert_out / "manifest.json").exists()
    assert len(list(cert_out.glob("*.pdf"))) == 4

    inv_out = tmp_path / "cli_invoices"
    inv_res = runner.invoke(
        cli_app,
        [
            "invoices",
            str(SAMPLES_DIR / "invoices.csv"),
            "--out-dir",
            str(inv_out),
            "--theme",
            "#0F172A",
        ],
    )
    assert inv_res.exit_code == 0
    assert (inv_out / "manifest.json").exists()
    assert len(list(inv_out.glob("*.pdf"))) == 3

    bad_res = runner.invoke(
        cli_app,
        ["certificates", str(tmp_path / "missing.csv")],
    )
    assert bad_res.exit_code == 1
