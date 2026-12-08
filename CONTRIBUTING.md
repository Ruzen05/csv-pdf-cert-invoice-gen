# Contributing to csv-pdf-cert-invoice-gen

Thank you for your interest in contributing to **pdf-docgen**!

## Development Setup

1. Clone the repository and sync dependencies with `uv`:
   ```bash
   uv sync --python 3.12
   ```
2. Run formatting and lint checks before committing:
   ```bash
   uv run ruff format .
   uv run ruff check .
   uv run ruff format --check .
   ```
3. Run the full test suite:
   ```bash
   uv run pytest -v
   ```

## Coding Standards

- Maintain strict `Decimal` arithmetic (`ROUND_HALF_UP`) for all monetary quantities, taxes, discounts, and totals—never use `float`.
- Keep all public functions and classes typed (`from __future__ import annotations`) with concise docstrings.
- Add unit or integration tests in `tests/` for every new feature or bug fix.
