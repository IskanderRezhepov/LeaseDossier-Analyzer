@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  where python >nul 2>nul
  if errorlevel 1 (
    echo Python ne naiden.
    echo Ustanovite Python 3.11 ili novee: https://www.python.org/downloads/windows/
    echo Pri ustanovke vklyuchite "Add Python to PATH".
    goto :error
  )
  set "PYTHON_LAUNCHER=python"
) else (
  set "PYTHON_LAUNCHER=py"
)
if not exist ".venv\Scripts\python.exe" (
  echo Pervyi zapusk: podgotovka programmy...
  %PYTHON_LAUNCHER% -m venv .venv
  if errorlevel 1 goto :error
  ".venv\Scripts\python.exe" -m pip install --upgrade pip
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
  if errorlevel 1 goto :error
)
".venv\Scripts\python.exe" run_folder_analysis.py
if errorlevel 1 goto :error
exit /b 0
:error
echo.
echo Programmu ne udalos zapustit. Smotrite README_RU.md.
pause
exit /b 1
