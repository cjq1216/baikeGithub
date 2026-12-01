#!/bin/sh
set -e

# Apply Alembic migrations; on a fresh database this creates all tables.
flask --app run db upgrade

# Only the app can opt in to trusting the reverse proxy's forwarded headers.
exec gunicorn --bind 0.0.0.0:8000 --workers 2 --threads 4 --timeout 30 \
     --forwarded-allow-ips='' --access-logfile - --error-logfile - \
     run:app
