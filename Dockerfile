# VoiceGuard Dockerfile
# Multi-stage build for Python 3.12 with uv package manager
# Optimized for production with non-root user and minimal attack surface

# Build stage - install dependencies
FROM python:3.12-slim AS builder

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

# Set environment variables
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Create virtual environment
ENV VENV_PATH=/opt/venv
RUN uv venv $VENV_PATH

# Copy dependency files
COPY pyproject.toml uv.lock ./

# Install dependencies
RUN uv pip install --no-cache --python $VENV_PATH/bin/python -r pyproject.toml

# Production stage
FROM python:3.12-slim AS production

# Install runtime dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Create non-root user
ARG UID=10001
RUN adduser \
    --disabled-password \
    --gecos "" \
    --home "/nonexistent" \
    --shell "/sbin/nologin" \
    --no-create-home \
    --uid ${UID} \
    appuser

# Copy virtual environment from builder
COPY --from=builder /opt/venv /opt/venv

# Set PATH, PYTHONPATH, and self-contained SQLite defaults
ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONPATH="/app/src" \
    DATABASE_BACKEND="sqlite" \
    SQLITE_PATH="/app/data/voiceguard.db"

# Set working directory
WORKDIR /app

# Copy application code, sample data, and scripts
COPY --chown=appuser:appuser src/ ./src/
COPY --chown=appuser:appuser sample_data/ ./sample_data/
COPY --chown=appuser:appuser scripts/ ./scripts/
COPY --chown=appuser:appuser pyproject.toml ./

# Create directories for runtime data
RUN mkdir -p /app/data /app/logs /app/models /app/reports /app/templates \
    && chown -R appuser:appuser /app

# Switch to non-root user
USER appuser

# Expose port
EXPOSE 8000

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD python -c "import httpx; httpx.get('http://localhost:8000/health', timeout=5)" || exit 1

# Run application
CMD ["uvicorn", "voiceguard.main:app", "--host", "0.0.0.0", "--port", "8000"]