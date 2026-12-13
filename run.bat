@echo off
cd /d "%~dp0"

if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" tattoo_drawer.py
) else (
    python tattoo_drawer.py
)

if errorlevel 1 (
    echo.
    echo [Ошибка] Программа завершилась с кодом %errorlevel%.
    pause
)
