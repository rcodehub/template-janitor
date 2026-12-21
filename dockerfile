# TemplateJanitor
# Debian 13 (trixie) base: newer system packages than bookworm, so fewer known vulnerabilities
FROM python:3.13-slim-trixie

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Install dependencies first for better layer caching. pip itself is upgraded for the install and then
# removed together with setuptools/wheel: the running app never needs them, and they were the source
# of several scanner findings (pip CVEs in the base image's bundled pip).
COPY requirements.txt .
RUN pip install --upgrade pip==26.3.1 \
 && pip install -r requirements.txt \
 && pip uninstall -y pip setuptools wheel \
 && rm -rf /root/.cache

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
