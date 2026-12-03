# syntax=docker/dockerfile:1

# 1. Interface React compilada
FROM node:24-alpine AS interface
WORKDIR /src/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY docs/marca/ /src/docs/marca/
COPY frontend/ ./
RUN npm run build

# 2. Pacote Python (wheel)
FROM python:3.12-slim AS pacote
WORKDIR /src
COPY backend/ ./
RUN pip wheel --no-cache-dir --no-deps --wheel-dir /wheels .

# 3. Imagem final
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    SKYLE_DATA_DIR=/data \
    SKYLE_STATIC_DIR=/app/static \
    SKYLE_README=/app/README.md \
    SKYLE_HOST=0.0.0.0 \
    SKYLE_PORT=8420
# git: git init de pastas novas e leitura de remoto e tags (nunca commit).
RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*
RUN useradd --system --uid 10001 --home-dir /app skyle \
    && mkdir -p /app /data \
    && chown skyle:skyle /data
WORKDIR /app
COPY --from=pacote /wheels /tmp/wheels
RUN pip install --no-cache-dir /tmp/wheels/*.whl && rm -rf /tmp/wheels
COPY --from=interface /src/frontend/dist /app/static
COPY README.md LICENSE TRADEMARKS.md THIRD-PARTY-NOTICES.md /app/
USER skyle
VOLUME ["/data"]
EXPOSE 8420
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8420/health', timeout=2)"]
CMD ["python", "-m", "skyle"]
