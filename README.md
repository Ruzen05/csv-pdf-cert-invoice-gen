# csv-pdf-cert-invoice-gen (`pdf-docgen`)

![Python 3.11+](https://img.shields.io/badge/python-3.11%20%7C%203.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688?logo=fastapi&logoColor=white)
![Typer CLI](https://img.shields.io/badge/CLI-Typer%20%2B%20Rich-4B32C3)
![Ruff](https://img.shields.io/badge/lint-ruff-D7FF64?logo=ruff&logoColor=black)
![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)

A production-grade Python toolkit, Typer CLI, and dark-mode FastAPI web studio for converting CSV files into **QR-verified landscape completion certificates** and **exact-Decimal grouped multi-line A4 invoices**—exported either to disk with a SHA-256 `manifest.json` or as ready-to-download ZIP archives.

---

## Architecture

```mermaid
flowchart LR
    A["CSV Input<br/>(Certificates or Grouped Invoices)"] --> B["Validator & Decimal Engine<br/>(csv_loader.py + models.py)"]
    B --> C["FPDF2 + QR Builder<br/>(pdf_builder.py + qrcode)"]
    C --> D["Personalized PDFs + manifest.json<br/>(Local Batch Dir or ZIP Stream)"]
```

### Key Capabilities

- **Zero Float Rounding Bugs**: All invoice quantities, unit prices, discounts, tax rates, and totals use `decimal.Decimal` quantized with `ROUND_HALF_UP`.
- **QR-Embedded Verification**: Every certificate embeds a PNG QR verification badge pointing to its credential URL; every invoice embeds a machine-readable QR reference payload.
- **Double-Bordered Landscape Certificates & Portrait A4 Invoices**: Crisp typography hierarchy, dynamic name sizing, multi-line description wrapping, and customizable brand hex colors.
- **Deterministic & Safe Filenames**: `sanitize_filename` strips path traversal and unsafe characters, prevents batch collisions, and pairs outputs with a SHA-256 `manifest.json`.
- **Dual Delivery Modes**: Use the Rich-powered CLI (`pdf-docgen` / `python -m pdf_docgen`) or the built-in dark-mode **CSV-to-PDF Studio** web app (`FastAPI`).

---

## Quickstart

### 1. Install with `uv`

```bash
uv sync --python 3.12
```

### 2. CLI Usage

Generate certificates from `samples/certificates.csv`:

```bash
uv run pdf-docgen certificates samples/certificates.csv --out-dir output/certificates --theme "#1D4ED8"
```

Generate multi-line grouped invoices from `samples/invoices.csv`:

```bash
uv run pdf-docgen invoices samples/invoices.csv --out-dir output/invoices --theme "#0F172A"
```

You can also invoke the package module directly:

```bash
uv run python -m pdf_docgen --help
```

### 3. Dark-Mode Web Studio

Start the FastAPI server:

```bash
uv run pdf-docgen serve --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000` in your browser to upload CSVs, pick a brand color, download sample schemas, and export ZIP archives containing personalized PDFs + `manifest.json`.

#### HTTP Endpoints

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/` | Dark-mode CSV-to-PDF Studio UI |
| `POST` | `/api/certificates` | Multipart upload (`file`, optional `theme_color`) -> ZIP archive |
| `POST` | `/api/invoices` | Multipart upload (`file`, optional `theme_color`) -> ZIP archive |
| `GET` | `/health` | Service health check JSON |

---

## CSV Schemas

### Certificates CSV (`samples/certificates.csv`)

Required columns: `recipient_name`, `course_title`, `completion_date`, `issuer_name`, `instructor_name`  
Optional column: `credential_id` (auto-generated deterministically via SHA-256 when left blank)

```csv
recipient_name,course_title,completion_date,issuer_name,instructor_name,credential_id
Ada Lovelace,Distributed Systems Architecture,2026-11-15,Antigravity Academy,Dr. Grace Hopper,CERT-2026-001
Linus Torvalds,Linux Kernel Internals & Systems Engineering,2026-11-25,Antigravity Academy,Dr. Ken Thompson,
```

### Grouped Multi-Line Invoices CSV (`samples/invoices.csv`)

Rows sharing the same `invoice_number` are grouped into one multi-line invoice. Invoice-level metadata must match across rows of the same invoice.

Required columns: `invoice_number`, `issue_date`, `due_date`, `seller_name`, `seller_email`, `client_name`, `client_email`, `currency`, `tax_rate`, `discount`, `item_description`, `quantity`, `unit_price`

```csv
invoice_number,issue_date,due_date,seller_name,seller_email,client_name,client_email,currency,tax_rate,discount,item_description,quantity,unit_price
INV-2026-1001,2026-12-01,2026-12-31,Northstar Labs LLC,billing@northstar.dev,Acme Robotics Inc.,ap@acmerobotics.io,USD,8.25,100.00,Platform Architecture Audit,12.5,180.00
INV-2026-1001,2026-12-01,2026-12-31,Northstar Labs LLC,billing@northstar.dev,Acme Robotics Inc.,ap@acmerobotics.io,USD,8.25,100.00,Automated PDF Pipeline Setup,1,950.00
```

---

## Configuration

Copy `.env.example` to `.env` to customize defaults:

```env
PDF_DOCGEN_OUT_DIR=output
PDF_DOCGEN_CERT_THEME=#1D4ED8
PDF_DOCGEN_INVOICE_THEME=#0F172A
PDF_DOCGEN_VERIFY_URL=https://verify.example.com/doc
PDF_DOCGEN_HOST=127.0.0.1
PDF_DOCGEN_PORT=8000
```

---

## Docker

Build and run the web studio in a container:

```bash
docker build -t pdf-docgen:latest .
docker run --rm -p 8000:8000 pdf-docgen:latest
```

---

## Development & CI

GitHub Actions (`.github/workflows/ci.yml`) runs Ruff linting, formatting checks, and the `pytest` suite across Python `3.11` and `3.12`:

```bash
uv run ruff format --check .
uv run ruff check .
uv run pytest -v
```

---

## License

MIT License — see [LICENSE](LICENSE).
