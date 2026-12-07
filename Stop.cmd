@echo off
pushd "%~dp0"
".venv\Scripts\python.exe" Scripts\run_app.py --stop
set "appExit=%ERRORLEVEL%"
popd
exit /b %appExit%
