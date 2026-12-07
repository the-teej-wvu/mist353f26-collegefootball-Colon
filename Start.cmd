@echo off
pushd "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Run Scripts\Setup.cmd first.
  popd
  exit /b 1
)
".venv\Scripts\python.exe" Scripts\run_app.py %*
set "appExit=%ERRORLEVEL%"
popd
exit /b %appExit%
