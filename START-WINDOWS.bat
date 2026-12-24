@echo off
REM ==========================================================
REM  H Diamond Jewellery - one-click start (Windows)
REM  Double-click this file. First run takes 1-2 minutes.
REM ==========================================================
cd /d "%~dp0"
title H Diamond Jewellery

REM Prefer Python 3.12 (the version the live site uses), then 3.13, then any Python 3.
set PY=python
where py >nul 2>nul && set PY=py -3
py -3.13 --version >nul 2>nul && set PY=py -3.13
py -3.12 --version >nul 2>nul && set PY=py -3.12
%PY% --version >nul 2>nul
if errorlevel 1 (
  echo.
  echo  Python is not installed. Install it from https://www.python.org/downloads/
  echo  and tick "Add python.exe to PATH" during installation. Then run this file again.
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo Creating virtual environment...
  %PY% -m venv .venv || (echo Could not create .venv & pause & exit /b 1)
)
call ".venv\Scripts\activate.bat"

echo Installing packages (first run only takes a while)...
python -m pip install --upgrade pip --quiet
python -m pip install -r requirements.txt --quiet || (echo Package install failed - check your internet connection. & pause & exit /b 1)

if not exist ".env" (
  echo Creating .env with a new secret key...
  python -c "import secrets,pathlib; t=pathlib.Path('.env.example').read_text(); pathlib.Path('.env').write_text(t.replace('replace-with-a-long-random-string', secrets.token_urlsafe(50)))"
)

REM New folder? Offers to bring the database and photos of your old project folder (next to this one).
python manage.py bring_old_data --auto

python manage.py migrate --noinput || (echo Database setup failed. & pause & exit /b 1)

REM Loads the original website texts once. Never creates products, customers, orders or reviews.
python manage.py setup_site
REM First run only: asks YOU to choose the admin username and password.
python manage.py ensure_admin

echo.
echo  ======================================================
echo   Website:          http://127.0.0.1:8000/
echo   Admin (sign in):  http://127.0.0.1:8000/account/login/
echo   Login:            the admin username/password you created
echo   Keep this window open. Close it to stop the website.
echo  ======================================================
echo.
start "" "http://127.0.0.1:8000/account/login/"
python manage.py runserver 127.0.0.1:8000
pause
