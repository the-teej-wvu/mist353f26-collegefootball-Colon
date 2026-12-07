"""Supports both `uvicorn API.main_apis:app` and the teacher's API-folder command."""

import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from API.app import app
