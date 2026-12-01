#!/usr/bin/env bash
set -e
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
echo "=========================================="
echo " 港超市格價王已啟動！"
echo " 電腦瀏覽器開啟：http://localhost:8000"
echo " 手機同一 Wi-Fi 開啟：http://<你部電腦IP>:8000"
echo "=========================================="
uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
