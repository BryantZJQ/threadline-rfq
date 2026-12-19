@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Creating a Python 3.12 environment...
  py -3.12 -m venv .venv
  if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" -c "import fastapi, uvicorn, pydantic, httpx, openpyxl, defusedxml, xlsxwriter, pypdf" 2>nul
if errorlevel 1 (
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
  if errorlevel 1 (
    echo Retrying the pinned requirements from official PyPI for this install only...
    ".venv\Scripts\python.exe" -m pip install --index-url https://pypi.org/simple -r requirements.txt
    if errorlevel 1 goto failed
  )
)
if not exist "frontend\dist\index.html" (
  pushd frontend
  call npm.cmd ci
  if errorlevel 1 goto buildfailed
  call npm.cmd run build
  if errorlevel 1 goto buildfailed
  popd
)
echo Threadline runs on http://127.0.0.1:8765
echo Leave this window open. Press Ctrl+C to stop.
".venv\Scripts\python.exe" -m threadline serve --local-chat --open
if errorlevel 1 goto failed
exit /b 0
:buildfailed
popd
:failed
echo Setup or start failed. Check Python 3.12, Node 22, the network and port 8765.
pause
exit /b 1
