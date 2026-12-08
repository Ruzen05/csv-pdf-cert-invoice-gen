# Changelog

All notable changes to this project will be documented in this file.

## [0.1.0] - 2026-12-08

### Added
- Typed domain models (`CertificateRecord`, `InvoiceLineItem`, `InvoiceRecord`, `GeneratedDocSummary`, `BatchResult`) with exact `Decimal` financial calculations.
- CSV loader and validator (`pdf_docgen.services.csv_loader`) supporting optional deterministic credential IDs and grouped multi-line invoices.
- FPDF2 + QR Code PDF rendering engine (`pdf_docgen.services.pdf_builder`) for landscape A4 certificates and portrait A4 invoices, plus `sanitize_filename`, batch output with `manifest.json`, and in-memory ZIP packaging.
- Typer + Rich CLI (`pdf-docgen certificates`, `pdf-docgen invoices`, `pdf-docgen serve`) and `python -m pdf_docgen` entrypoint.
- FastAPI dark-mode CSV-to-PDF Studio (`GET /`, `POST /api/certificates`, `POST /api/invoices`, `GET /health`).
- Sample datasets in `samples/`, Dockerfile, GitHub Actions CI matrix (`3.11`, `3.12`), and automated `pytest` + `pypdf` verification suite.
