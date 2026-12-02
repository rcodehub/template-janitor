#!/bin/bash
set -e

# Set default values if not provided
export TEMPLATE_DIR="${TEMPLATE_DIR:-/templates}"
export BACKUP_DIR="${BACKUP_DIR:-/backups}"
export CONFIG_DIR="${CONFIG_DIR:-/config}"

echo "Docker Template Manager Starting..."
echo "Template Directory: $TEMPLATE_DIR"
echo "Backup Directory: $BACKUP_DIR"
echo "Config Directory: $CONFIG_DIR"

# Files/folders the app creates are readable and writable by everyone by default (backups included).
# Set UMASK=022 (or similar) to tighten this.
umask "${UMASK:-000}"

# Verify directories exist and create if necessary
mkdir -p "$TEMPLATE_DIR"
mkdir -p "$BACKUP_DIR"
mkdir -p "$CONFIG_DIR"

# Make the backups folder (and existing backups) open to everyone unless disabled
if [ "${BACKUP_WORLD_ACCESS:-true}" != "false" ]; then
    chmod -R a+rwX "$BACKUP_DIR" 2>/dev/null || true
fi

# If command is provided, execute it (for tests)
# Otherwise start Flask app
if [ $# -gt 0 ]; then
    exec "$@"
else
    # Start Flask app
    exec gunicorn -b 0.0.0.0:8889 -w 1 --threads 4 --timeout 60 app:app
fi