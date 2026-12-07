Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
uv run --no-project --python 3.12 python Scripts\setup.py
