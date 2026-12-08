# Imagen única para los servicios en Python del gemelo (conector, gemelo, app y simulador).
# Cada servicio la arranca con un comando distinto (ver docker-compose.yml).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY gemelo_z400 ./gemelo_z400
COPY servicios ./servicios
COPY herramientas ./herramientas
COPY app.py ./
COPY .streamlit ./.streamlit
COPY static ./static

# datos/ (configuración y entradas del propietario) y runtime/ (lago, histórico y estado del gemelo)
# se montan como volúmenes: no van dentro de la imagen.
LABEL org.opencontainers.image.title="Gemelo digital Kawasaki Z400" \
      org.opencontainers.image.version="0.2.0"
