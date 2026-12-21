FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Reproducible install from the lock file.
COPY requirements.lock .
RUN pip install -r requirements.lock

COPY . .

# Run as an unprivileged user; the cache directory must be writable.
RUN useradd --create-home app && chown -R app:app /app
USER app

EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD python -c "import urllib.request as u; u.urlopen('http://localhost:8501/_stcore/health')"

# Secrets (GROQ_API_KEY, APP_PASSWORD, ...) are passed at run time, never baked in:
#   docker run -p 8501:8501 --env-file .env repo-intel
CMD ["streamlit", "run", "app.py", "--server.address=0.0.0.0", "--server.port=8501", "--server.headless=true"]
