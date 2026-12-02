# Docker Template Manager
FROM python:3.12-slim-bookworm

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Install dependencies first for better layer caching
COPY requirements.txt .
RUN pip install -r requirements.txt

# Application files
COPY app.py .
COPY static/ ./static/
COPY docker-entrypoint.sh /app/
# sed: strip any Windows line endings so the script always runs
RUN sed -i 's/\r$//' /app/docker-entrypoint.sh && chmod +x /app/docker-entrypoint.sh && mkdir -p /templates /backups /config

# NOTE: Runs as root on purpose. On Unraid, /var/run/docker.sock is root-owned and the
# templates (/boot/config/...) and appdata folders need root/nobody write access. A
# non-root user failed with "PermissionError(13, 'Permission denied')" on the socket.

EXPOSE 8889

HEALTHCHECK --interval=30s --timeout=10s --start-period=10s --retries=3 \
  CMD python -c "import requests; requests.get('http://localhost:8889/api/health', timeout=5).raise_for_status()"

ENTRYPOINT ["/app/docker-entrypoint.sh"]
CMD ["gunicorn", "-b", "0.0.0.0:8889", "-w", "1", "--threads", "4", "--timeout", "60", "app:app"]
