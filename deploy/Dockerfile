# syntax=docker/dockerfile:1
# 构建上下文必须是仓库根目录（compose 已通过 context: .. 指定）：
#   docker build -f deploy/Dockerfile -t sailcompass:latest .
#   docker compose -f deploy/docker-compose.yml build

# ---- 阶段 1：构建前端（Vite + vue-tsc）----
FROM node:20 AS frontend-build
WORKDIR /web
COPY frontend/package*.json ./
RUN npm ci || npm install
COPY frontend ./
RUN npm run build

# ---- 阶段 2：Python 运行时 ----
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# fonts-noto-cjk：演示生图用 Pillow 合成中文图片需要 CJK 字体
# curl：供 HEALTHCHECK 探测使用，避免额外安装 python 客户端
RUN apt-get update \
    && apt-get install -y --no-install-recommends fonts-noto-cjk curl \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

COPY backend ./backend

# 前端构建产物：后端静态根为 /app/frontend/dist
COPY --from=frontend-build /web/dist ./frontend/dist

# SQLite 数据与生图目录需对运行用户可写；uid 1000 与常见 ECS/CCE 运行用户对齐
RUN mkdir -p /app/data /app/frontend/generated \
    && useradd --create-home --uid 1000 appuser \
    && chown -R appuser:appuser /app

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD curl -f http://127.0.0.1:8000/api/v1/health || exit 1

CMD ["python", "-m", "uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000"]