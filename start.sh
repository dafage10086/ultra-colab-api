#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -d ".venv" ]; then
  echo "[1/2] 首次运行：正在创建虚拟环境并安装依赖..."
  python3 -m venv .venv
  .venv/bin/pip install -q -r requirements.txt
fi

echo "[2/2] 正在启动 Ultra Colab API 控制台 (http://127.0.0.1:8790)..."
exec .venv/bin/python -m app.main
