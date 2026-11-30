@echo off
chcp 65001 >nul
cd /d %~dp0
if not exist .venv (
  echo 建立虛擬環境...
  py -3 -m venv .venv || python -m venv .venv
)
call .venv\Scripts\activate.bat
pip install -r requirements.txt
echo.
echo 遊戲啟動中，請用 Chrome 開啟 http://127.0.0.1:5000
start "" http://127.0.0.1:5000
python app.py
pause
