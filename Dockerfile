FROM node:22-bookworm-slim AS web
WORKDIR /ui
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

FROM python:3.14-slim-trixie
ENV STATE_DIR=/data PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/tmp
RUN apt-get update && apt-get install -y --no-install-recommends fonts-noto-cjk libstdc++6 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir --only-binary=:all: -r requirements.txt
COPY archive/ ./archive/
COPY maintenance/ ./maintenance/
COPY manage.py ./
COPY --from=web /ui/dist ./web/dist
COPY ops/start.sh ops/health.py ./ops/
USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=6s --start-period=30s --retries=3 CMD ["python","ops/health.py"]
CMD ["sh","ops/start.sh"]
