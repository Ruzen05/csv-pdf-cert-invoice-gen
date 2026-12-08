"""FastAPI dark-mode CSV-to-PDF Studio web interface and ZIP export API."""

from __future__ import annotations

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import HTMLResponse, Response

from pdf_docgen import __version__
from pdf_docgen.config import get_settings, normalize_hex_color
from pdf_docgen.services.csv_loader import (
    CSVValidationError,
    parse_certificates_csv_text,
    parse_invoices_csv_text,
)
from pdf_docgen.services.pdf_builder import (
    DEFAULT_CERT_THEME,
    DEFAULT_INVOICE_THEME,
    build_certificates_zip,
    build_invoices_zip,
)

app = FastAPI(
    title="pdf-docgen Studio",
    description=(
        "Dark-mode CSV-to-PDF Studio for personalized certificates and multi-line invoices."
    ),
    version=__version__,
)

STUDIO_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>pdf-docgen | CSV-to-PDF Studio</title>
  <style>
    :root {
      --bg: #070b14;
      --surface: #0f172a;
      --surface-2: #162036;
      --border: #24324d;
      --text: #e2e8f0;
      --muted: #94a3b8;
      --accent: #3b82f6;
      --accent-hover: #2563eb;
      --success: #10b981;
      --danger: #f43f5e;
    }
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Inter, Roboto, sans-serif;
      background: radial-gradient(circle at top right, #172554 0%, var(--bg) 52%);
      color: var(--text);
      min-height: 100vh;
      line-height: 1.5;
      padding: 2rem 1rem 4rem;
    }
    .container { max-width: 960px; margin: 0 auto; }
    header {
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 1rem;
      margin-bottom: 2rem;
      padding-bottom: 1.25rem;
      border-bottom: 1px solid var(--border);
    }
    .brand { display: flex; align-items: center; gap: 0.75rem; }
    .badge {
      background: rgba(59, 130, 246, 0.16);
      color: #60a5fa;
      border: 1px solid rgba(59, 130, 246, 0.35);
      padding: 0.2rem 0.65rem;
      border-radius: 999px;
      font-size: 0.78rem;
      font-weight: 600;
    }
    h1 { font-size: 1.65rem; letter-spacing: -0.02em; }
    .subtitle { color: var(--muted); font-size: 0.95rem; margin-top: 0.2rem; }
    .tabs {
      display: inline-flex;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 0.3rem;
      margin-bottom: 1.5rem;
    }
    .tab-btn {
      background: transparent;
      color: var(--muted);
      border: none;
      padding: 0.6rem 1.25rem;
      border-radius: 8px;
      font-weight: 600;
      font-size: 0.92rem;
      cursor: pointer;
      transition: all 0.15s ease;
    }
    .tab-btn.active {
      background: var(--accent);
      color: #fff;
    }
    .grid {
      display: grid;
      grid-template-columns: 1.3fr 1fr;
      gap: 1.5rem;
    }
    @media (max-width: 800px) {
      .grid { grid-template-columns: 1fr; }
    }
    .card {
      background: rgba(15, 23, 42, 0.9);
      border: 1px solid var(--border);
      border-radius: 16px;
      padding: 1.5rem;
      box-shadow: 0 20px 45px rgba(0, 0, 0, 0.35);
    }
    .card h2 { font-size: 1.12rem; margin-bottom: 0.4rem; }
    .card p.desc { color: var(--muted); font-size: 0.88rem; margin-bottom: 1.25rem; }
    .dropzone {
      border: 2px dashed var(--border);
      border-radius: 12px;
      background: var(--surface-2);
      padding: 2rem 1.25rem;
      text-align: center;
      cursor: pointer;
      transition: border-color 0.15s ease, background 0.15s ease;
      margin-bottom: 1.25rem;
    }
    .dropzone.dragover {
      border-color: var(--accent);
      background: rgba(59, 130, 246, 0.08);
    }
    .dropzone input[type="file"] { display: none; }
    .file-label { font-weight: 600; color: #93c5fd; }
    .file-name { margin-top: 0.5rem; font-size: 0.85rem; color: var(--muted); }
    .row {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 1rem;
      margin-bottom: 1.25rem;
    }
    .color-group { display: flex; align-items: center; gap: 0.65rem; }
    input[type="color"] {
      width: 42px;
      height: 36px;
      border: 1px solid var(--border);
      border-radius: 8px;
      background: transparent;
      cursor: pointer;
      padding: 2px;
    }
    input[type="text"] {
      background: var(--surface-2);
      border: 1px solid var(--border);
      color: var(--text);
      padding: 0.45rem 0.7rem;
      border-radius: 8px;
      width: 110px;
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 0.88rem;
    }
    .btn {
      width: 100%;
      padding: 0.8rem 1.2rem;
      border-radius: 10px;
      border: none;
      background: var(--accent);
      color: #fff;
      font-weight: 600;
      font-size: 0.96rem;
      cursor: pointer;
      transition: background 0.15s ease;
    }
    .btn:hover:not(:disabled) { background: var(--accent-hover); }
    .btn:disabled { opacity: 0.6; cursor: not-allowed; }
    .btn-ghost {
      margin-top: 0.75rem;
      width: 100%;
      padding: 0.55rem 1rem;
      border-radius: 10px;
      border: 1px solid var(--border);
      background: transparent;
      color: var(--text);
      font-size: 0.85rem;
      font-weight: 500;
      cursor: pointer;
    }
    .btn-ghost:hover { background: var(--surface-2); }
    .status {
      margin-top: 1rem;
      padding: 0.75rem 1rem;
      border-radius: 10px;
      font-size: 0.88rem;
      display: none;
    }
    .status.ok {
      display: block;
      background: rgba(16, 185, 129, 0.12);
      border: 1px solid rgba(16, 185, 129, 0.35);
      color: #6ee7b7;
    }
    .status.err {
      display: block;
      background: rgba(244, 63, 94, 0.12);
      border: 1px solid rgba(244, 63, 94, 0.35);
      color: #fda4af;
    }
    .schema-list {
      list-style: none;
      display: flex;
      flex-wrap: wrap;
      gap: 0.4rem;
      margin-top: 0.75rem;
    }
    .schema-pill {
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 0.76rem;
      padding: 0.25rem 0.55rem;
      border-radius: 6px;
      background: var(--surface-2);
      border: 1px solid var(--border);
      color: #cbd5e1;
    }
    .schema-pill.opt { color: #94a3b8; border-style: dashed; }
    .features { margin-top: 1.25rem; font-size: 0.86rem; color: var(--muted); }
    .features li { margin-left: 1.1rem; margin-bottom: 0.35rem; }
  </style>
</head>
<body>
  <div class="container">
    <header>
      <div>
        <div class="brand">
          <h1>CSV-to-PDF Studio</h1>
          <span class="badge">pdf-docgen</span>
        </div>
        <p class="subtitle">
          Batch-render QR-verified certificates &amp; Decimal-accurate invoices as ZIP archives.
        </p>
      </div>
      <span class="badge">FastAPI + FPDF2 + QR</span>
    </header>

    <div class="tabs" role="tablist">
      <button class="tab-btn active" data-mode="certificates" type="button">Certificates</button>
      <button class="tab-btn" data-mode="invoices" type="button">Invoices</button>
    </div>

    <div class="grid">
      <section class="card">
        <h2 id="panel-title">Generate Personalized Certificates</h2>
        <p class="desc" id="panel-desc">
          Upload a CSV of graduates to generate landscape A4 PDFs with QR badges and manifest.json.
        </p>

        <form id="upload-form">
          <label class="dropzone" id="dropzone">
            <input type="file" id="csv-file" accept=".csv,text/csv" required />
            <div class="file-label">Click to select CSV or drag &amp; drop here</div>
            <div class="file-name" id="file-name">No file selected</div>
          </label>

          <div class="row">
            <label for="theme-hex" style="font-size: 0.9rem; color: var(--muted);">
              Brand Theme Color
            </label>
            <div class="color-group">
              <input
                type="color"
                id="theme-picker"
                value="#1D4ED8"
                aria-label="Pick theme color"
              />
              <input
                type="text"
                id="theme-hex"
                value="#1D4ED8"
                maxlength="7"
                aria-label="Hex theme color"
              />
            </div>
          </div>

          <button class="btn" id="submit-btn" type="submit">Build &amp; Download ZIP</button>
          <button class="btn-ghost" id="download-sample-btn" type="button">
            Download Sample CSV
          </button>
          <div class="status" id="status-box"></div>
        </form>
      </section>

      <aside class="card">
        <h2>Expected CSV Schema</h2>
        <p class="desc" id="schema-note">
          Required and optional columns for the selected generator:
        </p>
        <ul class="schema-list" id="schema-list"></ul>
        <ul class="features">
          <li>Exact <code>Decimal</code> rounding (zero floating-point drift).</li>
          <li>Embedded PNG QR verification / payment reference badges.</li>
          <li>Cross-platform sanitized filenames + <code>manifest.json</code>.</li>
        </ul>
      </aside>
    </div>
  </div>

  <script>
    const MODES = {
      certificates: {
        title: "Generate Personalized Certificates",
        desc: [
          "Upload a CSV of graduates to generate landscape A4 PDFs",
          "with QR verification badges and manifest.json."
        ].join(" "),
        endpoint: "/api/certificates",
        zipName: "certificates_batch.zip",
        defaultTheme: "#1D4ED8",
        sampleFilename: "certificates_sample.csv",
        sampleCsv: [
          [
            "recipient_name", "course_title", "completion_date",
            "issuer_name", "instructor_name", "credential_id"
          ].join(","),
          [
            "Ada Lovelace", "Distributed Systems Architecture", "2026-11-15",
            "Antigravity Academy", "Dr. Grace Hopper", "CERT-2026-001"
          ].join(","),
          [
            "Alan Turing", "Applied Cryptography & Security", "2026-11-18",
            "Antigravity Academy", "Prof. Whitfield Diffie", ""
          ].join(",")
        ].join("\\n"),
        columns: [
          { name: "recipient_name", opt: false },
          { name: "course_title", opt: false },
          { name: "completion_date", opt: false },
          { name: "issuer_name", opt: false },
          { name: "instructor_name", opt: false },
          { name: "credential_id (optional)", opt: true }
        ]
      },
      invoices: {
        title: "Generate Grouped Multi-Line Invoices",
        desc: [
          "Upload a multi-line invoice CSV grouped by invoice_number",
          "to render A4 invoices with Decimal totals."
        ].join(" "),
        endpoint: "/api/invoices",
        zipName: "invoices_batch.zip",
        defaultTheme: "#0F172A",
        sampleFilename: "invoices_sample.csv",
        sampleCsv: [
          [
            "invoice_number", "issue_date", "due_date", "seller_name", "seller_email",
            "client_name", "client_email", "currency", "tax_rate", "discount",
            "item_description", "quantity", "unit_price"
          ].join(","),
          [
            "INV-2026-1001", "2026-12-01", "2026-12-31", "Northstar Labs LLC",
            "billing@northstar.dev", "Acme Robotics Inc.", "ap@acmerobotics.io",
            "USD", "8.25", "100.00", "Platform Architecture Audit", "12.5", "180.00"
          ].join(","),
          [
            "INV-2026-1001", "2026-12-01", "2026-12-31", "Northstar Labs LLC",
            "billing@northstar.dev", "Acme Robotics Inc.", "ap@acmerobotics.io",
            "USD", "8.25", "100.00", "Automated PDF Pipeline Setup", "1", "950.00"
          ].join(",")
        ].join("\\n"),
        columns: [
          { name: "invoice_number", opt: false },
          { name: "issue_date", opt: false },
          { name: "due_date", opt: false },
          { name: "seller_name", opt: false },
          { name: "seller_email", opt: false },
          { name: "client_name", opt: false },
          { name: "client_email", opt: false },
          { name: "currency", opt: false },
          { name: "tax_rate", opt: false },
          { name: "discount", opt: false },
          { name: "item_description", opt: false },
          { name: "quantity", opt: false },
          { name: "unit_price", opt: false }
        ]
      }
    };

    let currentMode = "certificates";
    const tabBtns = document.querySelectorAll(".tab-btn");
    const panelTitle = document.getElementById("panel-title");
    const panelDesc = document.getElementById("panel-desc");
    const schemaList = document.getElementById("schema-list");
    const picker = document.getElementById("theme-picker");
    const hexInput = document.getElementById("theme-hex");
    const fileInput = document.getElementById("csv-file");
    const fileNameEl = document.getElementById("file-name");
    const dropzone = document.getElementById("dropzone");
    const form = document.getElementById("upload-form");
    const submitBtn = document.getElementById("submit-btn");
    const statusBox = document.getElementById("status-box");
    const sampleBtn = document.getElementById("download-sample-btn");

    function renderMode(mode) {
      currentMode = mode;
      const cfg = MODES[mode];
      tabBtns.forEach(b => b.classList.toggle("active", b.dataset.mode === mode));
      panelTitle.textContent = cfg.title;
      panelDesc.textContent = cfg.desc;
      picker.value = cfg.defaultTheme;
      hexInput.value = cfg.defaultTheme;
      schemaList.innerHTML = cfg.columns
        .map(c => `<li class="schema-pill ${c.opt ? "opt" : ""}">${c.name}</li>`)
        .join("");
      statusBox.className = "status";
      statusBox.textContent = "";
    }

    tabBtns.forEach(btn => btn.addEventListener("click", () => renderMode(btn.dataset.mode)));
    picker.addEventListener("input", () => { hexInput.value = picker.value.toUpperCase(); });
    hexInput.addEventListener("input", () => {
      if (/^#[0-9a-fA-F]{6}$/.test(hexInput.value.trim())) {
        picker.value = hexInput.value.trim();
      }
    });

    fileInput.addEventListener("change", () => {
      fileNameEl.textContent = fileInput.files[0] ? fileInput.files[0].name : "No file selected";
    });

    dropzone.addEventListener("dragover", e => {
      e.preventDefault();
      dropzone.classList.add("dragover");
    });
    dropzone.addEventListener("dragleave", () => dropzone.classList.remove("dragover"));
    dropzone.addEventListener("drop", e => {
      e.preventDefault();
      dropzone.classList.remove("dragover");
      if (e.dataTransfer.files.length) {
        fileInput.files = e.dataTransfer.files;
        fileNameEl.textContent = e.dataTransfer.files[0].name;
      }
    });

    sampleBtn.addEventListener("click", () => {
      const cfg = MODES[currentMode];
      const blob = new Blob([cfg.sampleCsv], { type: "text/csv;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = cfg.sampleFilename;
      a.click();
      URL.revokeObjectURL(url);
    });

    form.addEventListener("submit", async e => {
      e.preventDefault();
      const file = fileInput.files[0];
      if (!file) return;
      const cfg = MODES[currentMode];
      const formData = new FormData();
      formData.append("file", file);
      formData.append("theme_color", hexInput.value.trim());

      submitBtn.disabled = true;
      submitBtn.textContent = "Rendering PDFs...";
      statusBox.className = "status";
      try {
        const res = await fetch(cfg.endpoint, { method: "POST", body: formData });
        if (!res.ok) {
          const payload = await res.json().catch(() => ({ detail: "Request failed" }));
          throw new Error(payload.detail || "Failed to generate PDFs");
        }
        const blob = await res.blob();
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = cfg.zipName;
        a.click();
        URL.revokeObjectURL(url);
        const count = res.headers.get("X-Document-Count") || "Batch";
        statusBox.className = "status ok";
        statusBox.textContent = `Success! Downloaded ${count} PDF(s) inside ${cfg.zipName}.`;
      } catch (err) {
        statusBox.className = "status err";
        statusBox.textContent = err.message;
      } finally {
        submitBtn.disabled = false;
        submitBtn.textContent = "Build & Download ZIP";
      }
    });

    renderMode("certificates");
  </script>
</body>
</html>
"""


async def _read_uploaded_csv(upload: UploadFile) -> str:
    """Read and UTF-8 decode an uploaded CSV file."""
    raw_bytes = await upload.read()
    try:
        return raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(
            status_code=400,
            detail="Uploaded file must be valid UTF-8 encoded CSV text.",
        ) from exc


@app.get("/", response_class=HTMLResponse)
async def studio_index() -> HTMLResponse:
    """Serve the dark-mode CSV-to-PDF Studio web interface."""
    return HTMLResponse(content=STUDIO_HTML)


@app.get("/health")
async def health_check() -> dict[str, str]:
    """Return service health metadata."""
    return {"status": "ok", "service": "pdf-docgen", "version": __version__}


@app.post("/api/certificates")
async def create_certificates_zip(
    file: UploadFile = File(...),  # noqa: B008
    theme_color: str = Form(DEFAULT_CERT_THEME),
) -> Response:
    """Generate personalized certificate PDFs from an uploaded CSV and return a ZIP archive."""
    settings = get_settings()
    try:
        normalized_theme = normalize_hex_color(theme_color)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    csv_text = await _read_uploaded_csv(file)
    try:
        records = parse_certificates_csv_text(csv_text)
    except CSVValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    zip_bytes, batch = build_certificates_zip(
        records,
        theme_color=normalized_theme,
        verify_base_url=settings.verify_base_url,
    )
    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={
            "Content-Disposition": 'attachment; filename="certificates_batch.zip"',
            "X-Document-Count": str(batch.count),
        },
    )


@app.post("/api/invoices")
async def create_invoices_zip(
    file: UploadFile = File(...),  # noqa: B008
    theme_color: str = Form(DEFAULT_INVOICE_THEME),
) -> Response:
    """Generate personalized multi-line invoice PDFs from a CSV and return a ZIP archive."""
    settings = get_settings()
    try:
        normalized_theme = normalize_hex_color(theme_color)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    csv_text = await _read_uploaded_csv(file)
    try:
        invoices = parse_invoices_csv_text(csv_text)
    except CSVValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    zip_bytes, batch = build_invoices_zip(
        invoices,
        theme_color=normalized_theme,
        verify_base_url=settings.verify_base_url,
    )
    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={
            "Content-Disposition": 'attachment; filename="invoices_batch.zip"',
            "X-Document-Count": str(batch.count),
        },
    )
