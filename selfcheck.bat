@echo off
rem Self-check: Jarvis checks its keys, sign-ins, voices, wake word, mic and screens by itself.
rem Same as the "Run self-check" button in Settings > "?" (Tests to run). Changes nothing, sends nothing.
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo Run setup.bat first to set Jarvis up.
  pause
  exit /b
)
.venv\Scripts\python -m jarvis --self-check
echo.
echo Pictures of every screen are in %APPDATA%\Jarvis\selfcheck
pause
