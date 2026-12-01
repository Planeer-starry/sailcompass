#!/usr/bin/env bash
# scripts/setup.sh —— 一键安装（Linux / macOS / git-bash）
# 步骤：创建 .venv → 安装 backend/requirements.txt → frontend npm ci（失败回退 npm install）→ npm run build
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
echo "[setup] 仓库根: $ROOT"

if command -v python3 >/dev/null 2>&1; then
  PY=python3
elif command -v python >/dev/null 2>&1; then
  PY=python
else
  echo "[setup] 错误: 未找到 python3/python，请先安装 Python 3.10+" >&2
  exit 1
fi

if [ ! -d .venv ]; then
  echo "[setup] 创建虚拟环境 .venv"
  "$PY" -m venv .venv
fi

if [ -x .venv/bin/python ]; then
  VPY=.venv/bin/python
elif [ -x .venv/Scripts/python.exe ]; then
  VPY=.venv/Scripts/python.exe
else
  echo "[setup] 错误: .venv 中未找到 python 解释器" >&2
  exit 1
fi

echo "[setup] 升级 pip"
"$VPY" -m pip install --upgrade pip

echo "[setup] 安装后端依赖 backend/requirements.txt"
"$VPY" -m pip install -r backend/requirements.txt

if ! command -v npm >/dev/null 2>&1; then
  echo "[setup] 错误: 未找到 npm，请先安装 Node.js 20+ 并加入 PATH" >&2
  exit 1
fi

(
  cd frontend
  if [ -f package-lock.json ]; then
    echo "[setup] npm ci"
    if ! npm ci; then
      echo "[setup] npm ci 失败，回退 npm install"
      npm install
    fi
  else
    echo "[setup] npm install"
    npm install
  fi
  echo "[setup] npm run build"
  npm run build
)

echo "[setup] 完成。后端启动示例: .venv/bin/python -m uvicorn app.main:app --app-dir backend"
echo "[setup] 前端产物: frontend/dist"