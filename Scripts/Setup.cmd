@echo off
pushd "%~dp0.."
where uv >nul 2>nul
if errorlevel 1 (
  echo Install uv from https://docs.astral.sh/uv/getting-started/installation/ then run Setup.cmd again.
  popd
  exit /b 1
)
uv run --no-project --python 3.12 python Scripts\setup.py %*
set "appExit=%ERRORLEVEL%"
popd
exit /b %appExit%
