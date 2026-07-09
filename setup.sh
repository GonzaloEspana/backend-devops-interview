```
#!/usr/bin/env bash
set -e

echo "🚀 Construyendo el entorno del proyecto (Python, uv, dependencias)..."
docker compose build

echo "📦 Levantando la base de datos Postgres..."
docker compose up -d db
sleep 4 # Esperamos a que Postgres despierte

echo "🏗️ Aplicando migraciones..."
# 'run --rm web' ejecuta un comando temporal en el contenedor de Django y luego se borra
docker compose run --rm web uv run python manage.py migrate

echo "🌱 Poblando la base de datos (Seed)..."
docker compose run --rm web uv run python manage.py seed

echo "✅ ¡Configuración terminada con éxito!"
echo "👉 Para iniciar el servidor, simplemente ejecuta: docker compose up web"
```
