@echo off
cd /d "%~dp0"
if not exist .venv python -m venv .venv
call .venv\Scripts\activate.bat
pip install -q -r requirements.txt || goto fin
python manage.py makemigrations core || goto fin
python manage.py migrate || goto fin
start "" http://127.0.0.1:8000
python manage.py runserver 127.0.0.1:8000
:fin
pause
