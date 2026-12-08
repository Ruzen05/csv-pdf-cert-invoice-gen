FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PDF_DOCGEN_HOST=0.0.0.0 \
    PDF_DOCGEN_PORT=8000

WORKDIR /app

COPY --from=ghcr.io/astral-sh/uv:0.5 /uv /uvx /bin/

COPY pyproject.toml README.md ./
COPY src ./src
COPY samples ./samples

RUN uv sync --no-dev --no-editable

EXPOSE 8000

CMD ["uv", "run", "--no-dev", "pdf-docgen", "serve", "--host", "0.0.0.0", "--port", "8000"]
