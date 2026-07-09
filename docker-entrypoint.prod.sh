#!/usr/bin/env bash
set -e

echo "Aplicando migraciones..."
python manage.py migrate --no-input

# Nota: Omitimos el seeding de la base de datos en producción

echo "Iniciando Gunicorn con Uvicorn (ASGI)..."
exec gunicorn core.asgi:application -k uvicorn.workers.UvicornWorker --bind 0.0.0.0:8000 --workers 4
