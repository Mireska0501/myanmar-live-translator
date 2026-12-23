@echo off
REM Windows launcher for Myanmar Live Translator (port).
REM   start.bat                -> Gradio GUI (http://127.0.0.1:7860)
REM   start.bat --direction my2en -> CLI run with those args
REM   start.bat --list-devices -> CLI device list
REM   start.bat --setup        -> create parent venv + install packages
REM Works from any directory: paths are resolved relative to this script.
setlocal
set "ROOT=%~dp0"
set "ROOT=%ROOT:~0,-1%"
set "PARENT=%ROOT%\.."
set "VENV=%PARENT%\.venv"
set "PY=%VENV%\Scripts\python.exe"

if "%~1"=="--setup" goto :setup
if "%~1"=="--help" goto :usage
if "%~1"=="-h" goto :usage

if not exist "%PY%" (
  echo Python venv not found: %PY%
  echo Run: start.bat --setup
  exit /b 1
)
set "PYTHONPATH=%ROOT%\src"
set "HF_HOME=%PARENT%\.cache\huggingface"
if "%~1"=="" (
  "%PY%" -m myanmar_live_translator --gui
) else (
  "%PY%" -m myanmar_live_translator %*
)
exit /b %ERRORLEVEL%

:setup
set "PYLAUNCHER=py"
where py >nul 2>nul
if %ERRORLEVEL% neq 0 set "PYLAUNCHER=python"
where %PYLAUNCHER% >nul 2>nul
if %ERRORLEVEL% neq 0 (
  echo Python not found. Install Python 3.11+ from python.org,
  echo tick "Add python.exe to PATH", then run start.bat --setup again.
  exit /b 1
)
if not exist "%VENV%\Scripts\python.exe" (
  if "%PYLAUNCHER%"=="py" (
    py -3.12 -m venv "%VENV%" 2>nul || py -3 -m venv "%VENV%"
  ) else (
    python -m venv "%VENV%"
  )
)
"%PY%" -m pip install --upgrade pip
"%PY%" -m pip install -e "%ROOT%[windows]"
if %ERRORLEVEL% neq 0 (
  echo Setup FAILED during pip install. See the error above and retry.
  exit /b 1
)
echo Setup done. Model weights are NOT downloaded; see WINDOWS.md.
exit /b 0

:usage
echo Myanmar Live Translator - Windows launcher
echo.
echo   start.bat                       Start GUI (default)
echo   start.bat --direction my2en     CLI: Myanmar -^> English
echo   start.bat --list-devices        CLI: list audio devices
echo   start.bat --setup               Create venv + install Python packages
echo   start.bat --help                This help
exit /b 0
