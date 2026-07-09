FROM python:3.14-rc-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

# Configuramos variables de entorno para que Python y uv
ENV PYTHONUNBUFFERED=1
ENV UV_SYSTEM_PYTHON=1

# Creamos la carpeta de trabajo
WORKDIR /app

# Copiamos primero los archivos de dependencias (para aprovechar el caché de Docker)
COPY pyproject.toml uv.lock ./

# Instalamos las dependencias
RUN uv sync --frozen

# Copiamos el resto del proyecto
COPY . .

# Copiamos el script de inicialización
COPY docker-entrypoint.sh /app/
RUN chmod +x /app/docker-entrypoint.sh

EXPOSE 8000

# Ejecuta el script de inicialización
ENTRYPOINT ["/bin/bash", "/app/docker-entrypoint.sh"]
