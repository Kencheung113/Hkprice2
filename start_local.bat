@echo off
python -m venv .venv
call .venv\Scripts\activate.bat
pip install -r requirements.txt
echo ==========================================
echo  HK Supermarket Price Watch Started!
echo  PC Browser: http://localhost:8000
echo  Phone (same Wi-Fi): http://YOUR_PC_IP:8000
echo ==========================================
uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
