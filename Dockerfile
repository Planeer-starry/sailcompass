# syntax=docker/dockerfile:1

# ---- 阶段 1：构建前端（Vite）----
FROM node:20 AS frontend-build
WORKDIR /web
COPY frontend/package*.json ./
RUN npm ci || npm install
COPY frontend ./
RUN npm run build

# ---- 阶段 2：Python 运行时 ----
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# 离线演示生图用 Pillow 合成中文图片，需要 CJK 字体
RUN apt-get update \
    && apt-get install -y --no-install-recommends fonts-noto-cjk \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY backend ./backend

# 前端构建产物：后端静态根优先 /app/frontend/dist
COPY --from=frontend-build /web/dist /app/frontend/dist

# 生图目录需对运行用户可写，容器以非 root 身份运行
RUN mkdir -p /app/frontend/generated \
    && useradd --create-home --uid 1000 appuser \
    && chown -R appuser:appuser /app

USER appuser

EXPOSE 8000

CMD ["python", "-m", "uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000"]