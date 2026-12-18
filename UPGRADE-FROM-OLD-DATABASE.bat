@echo off
REM ==========================================================================
REM  H Diamond Jewellery - move your data from the OLD project into this one.
REM  Use this ONCE, in this NEW folder, when upgrading.
REM  Your old database file is only READ - it is never changed.
REM ==========================================================================
cd /d "%~dp0"
title H Diamond Jewellery - upgrade from old database

if exist "db.sqlite3" goto already_has_db

where py >nul 2>nul && (set PY=py -3) || (set PY=python)
%PY% --version >nul 2>nul
if errorlevel 1 goto no_python

echo.
echo  This copies everything from your OLD database into this new version:
echo  accounts and passwords, products, orders, reviews, settings, pages ...
echo.
set "OLD=D:\hdiamond-backup\db.sqlite3"
set /p "OLD=Full path of your OLD database file - press Enter for D:\hdiamond-backup\db.sqlite3 : "
set "OLD=%OLD:"=%"
if not exist "%OLD%" goto old_missing

set "OLDDIR=D:\hdiamond-jewellery"
set /p "OLDDIR=Your OLD project folder, to copy uploaded photos from - press Enter for D:\hdiamond-jewellery : "
set "OLDDIR=%OLDDIR:"=%"

if not exist ".venv\Scripts\python.exe" (
  echo Creating virtual environment...
  %PY% -m venv .venv
)
if not exist ".venv\Scripts\python.exe" goto venv_failed
call ".venv\Scripts\activate.bat"

echo Installing packages - the first time this takes a few minutes...
python -m pip install --upgrade pip --quiet
python -m pip install -r requirements.txt --quiet
if errorlevel 1 goto pip_failed

if exist "%OLDDIR%\.env" if not exist ".env" copy "%OLDDIR%\.env" ".env" >nul
if not exist ".env" python -c "import secrets,pathlib; t=pathlib.Path('.env.example').read_text(); pathlib.Path('.env').write_text(t.replace('replace-with-a-long-random-string', secrets.token_urlsafe(50)))"

echo.
python manage.py import_old_database "%OLD%"
if errorlevel 1 goto import_failed

if exist "%OLDDIR%\media" (
  echo Copying uploaded photos...
  xcopy "%OLDDIR%\media" "media\" /E /I /Y /Q >nul
)
if exist "%OLDDIR%\static\images" (
  echo Copying your website images...
  xcopy "%OLDDIR%\static\images" "static\images\" /E /I /Y /Q >nul
)
python manage.py setup_site --attach-images

echo.
echo  ======================================================
echo   Finished. Your data is in this new folder.
echo   Now double-click START-WINDOWS.bat to open the site,
echo   and log in with your usual admin account.
echo   Keep your old folder and backup until you have checked everything.
echo  ======================================================
pause
exit /b 0

:already_has_db
echo.
echo  This folder already has a database - db.sqlite3.
echo  Run this file only in the NEW, freshly unzipped folder, before starting the site.
echo  If this IS the new folder and you started it by mistake, delete db.sqlite3 in THIS folder only
echo  and run this file again. Never delete the database in your old folder or in your backup.
pause
exit /b 1

:no_python
echo.
echo  Python is not installed. Install it from https://www.python.org/downloads/
echo  and tick "Add python.exe to PATH" during installation. Then run this file again.
pause
exit /b 1

:old_missing
echo.
echo  Could not find the old database: %OLD%
echo  Check the path. Your backup copy is usually D:\hdiamond-backup\db.sqlite3
pause
exit /b 1

:venv_failed
echo.
echo  Could not create the .venv folder. Check that Python is installed correctly.
pause
exit /b 1

:pip_failed
echo.
echo  Package install failed - check your internet connection and run this file again.
pause
exit /b 1

:import_failed
echo.
echo  The import stopped - see the message above. Nothing in your old database was changed.
echo  If this folder now has a db.sqlite3, delete it in THIS folder only before trying again.
pause
exit /b 1
