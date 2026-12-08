"""Typer + Rich command-line interface for pdf-docgen."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
import uvicorn
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from pdf_docgen.config import get_settings, normalize_hex_color
from pdf_docgen.services.csv_loader import (
    CSVValidationError,
    load_certificates_csv,
    load_invoices_csv,
)
from pdf_docgen.services.pdf_builder import (
    DEFAULT_CERT_THEME,
    DEFAULT_INVOICE_THEME,
    generate_certificates_batch,
    generate_invoices_batch,
)

app = typer.Typer(
    name="pdf-docgen",
    help="Generate personalized PDF certificates and multi-line invoices from CSV files.",
    no_args_is_help=True,
    rich_markup_mode="rich",
)
console = Console()


@app.command()
def certificates(
    csv_path: Annotated[
        Path,
        typer.Argument(help="Path to the input certificates CSV file."),
    ],
    out_dir: Annotated[
        Path,
        typer.Option("--out-dir", "-o", help="Directory where PDFs and manifest.json are written."),
    ] = Path("output/certificates"),
    theme: Annotated[
        str,
        typer.Option("--theme", "-t", help="Primary hex accent color (e.g. #1D4ED8)."),
    ] = DEFAULT_CERT_THEME,
) -> None:
    """Render personalized landscape PDF certificates from a CSV file."""
    settings = get_settings()
    try:
        normalized_theme = normalize_hex_color(theme)
        records = load_certificates_csv(csv_path)
    except (FileNotFoundError, CSVValidationError, ValueError) as exc:
        console.print(f"[bold red]Error:[/bold red] {exc}")
        raise typer.Exit(code=1) from exc

    batch = generate_certificates_batch(
        records,
        out_dir=out_dir,
        theme_color=normalized_theme,
        verify_base_url=settings.verify_base_url,
    )

    table = Table(title="Generated Certificates", show_lines=False)
    table.add_column("Credential ID", style="cyan", no_wrap=True)
    table.add_column("Recipient", style="bold white")
    table.add_column("Filename", style="green")
    table.add_column("Size", justify="right")

    for doc in batch.documents:
        table.add_row(
            doc.identifier,
            doc.recipient_or_client,
            doc.filename,
            f"{doc.file_size_bytes:,} B",
        )

    console.print(table)
    console.print(
        Panel.fit(
            f"[bold green]Generated {batch.count} certificate PDF(s)[/bold green]\n"
            f"Output dir: [cyan]{batch.output_dir}[/cyan]\n"
            f"Manifest:   [cyan]{batch.manifest_path}[/cyan]",
            title="pdf-docgen",
        )
    )


@app.command()
def invoices(
    csv_path: Annotated[
        Path,
        typer.Argument(help="Path to the input grouped invoices CSV file."),
    ],
    out_dir: Annotated[
        Path,
        typer.Option("--out-dir", "-o", help="Directory where PDFs and manifest.json are written."),
    ] = Path("output/invoices"),
    theme: Annotated[
        str,
        typer.Option("--theme", "-t", help="Primary hex brand color (e.g. #0F172A)."),
    ] = DEFAULT_INVOICE_THEME,
) -> None:
    """Render styled portrait A4 PDF invoices from a multi-line CSV file."""
    settings = get_settings()
    try:
        normalized_theme = normalize_hex_color(theme)
        records = load_invoices_csv(csv_path)
    except (FileNotFoundError, CSVValidationError, ValueError) as exc:
        console.print(f"[bold red]Error:[/bold red] {exc}")
        raise typer.Exit(code=1) from exc

    batch = generate_invoices_batch(
        records,
        out_dir=out_dir,
        theme_color=normalized_theme,
        verify_base_url=settings.verify_base_url,
    )

    table = Table(title="Generated Invoices", show_lines=False)
    table.add_column("Invoice #", style="cyan", no_wrap=True)
    table.add_column("Client", style="bold white")
    table.add_column("Total", justify="right", style="magenta")
    table.add_column("Filename", style="green")

    for doc in batch.documents:
        total_display = f"{doc.currency} {doc.total}" if doc.total and doc.currency else "-"
        table.add_row(
            doc.identifier,
            doc.recipient_or_client,
            total_display,
            doc.filename,
        )

    console.print(table)
    console.print(
        Panel.fit(
            f"[bold green]Generated {batch.count} invoice PDF(s)[/bold green]\n"
            f"Output dir: [cyan]{batch.output_dir}[/cyan]\n"
            f"Manifest:   [cyan]{batch.manifest_path}[/cyan]",
            title="pdf-docgen",
        )
    )


@app.command()
def serve(
    host: Annotated[str | None, typer.Option("--host", help="Bind host address.")] = None,
    port: Annotated[int | None, typer.Option("--port", help="Bind TCP port.")] = None,
    reload: Annotated[bool, typer.Option("--reload", help="Enable auto-reload for dev.")] = False,
) -> None:
    """Launch the dark-mode FastAPI CSV-to-PDF Studio web application."""
    settings = get_settings()
    bind_host = host or settings.web_host
    bind_port = port or settings.web_port
    console.print(
        Panel.fit(
            f"Starting [bold cyan]CSV-to-PDF Studio[/bold cyan] at "
            f"[underline]http://{bind_host}:{bind_port}[/underline]",
            title="pdf-docgen serve",
        )
    )
    uvicorn.run("pdf_docgen.web:app", host=bind_host, port=bind_port, reload=reload)
