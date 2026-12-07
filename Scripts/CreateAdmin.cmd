@echo off
pushd "%~dp0.."
".venv\Scripts\python.exe" Scripts\create_admin.py
set "appExit=%ERRORLEVEL%"
popd
exit /b %appExit%
