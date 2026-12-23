"""
Where Deal Hunter keeps its files.

- Installed on Windows (the normal case): %LOCALAPPDATA%\\DealHunter\\data
  so updating or reinstalling the app never touches your data.
- Running from the source folder on another system, or when a file named
  "portable.txt" exists next to main.py: the project's own "data" folder.
- Tests set DEALHUNTER_DATA_DIR so they never touch your real data.
"""

import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _default_data_dir() -> Path:
    if os.environ.get("DEALHUNTER_DATA_DIR"):
        return Path(os.environ["DEALHUNTER_DATA_DIR"])
    if (PROJECT_ROOT / "portable.txt").exists():
        return PROJECT_ROOT / "data"
    if sys.platform == "win32" and os.environ.get("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"]) / "DealHunter" / "data"
    return PROJECT_ROOT / "data"


DATA_DIR = _default_data_dir()
DB_PATH = DATA_DIR / "deal_hunter.db"
LOG_DIR = DATA_DIR / "logs"
IMAGE_DIR = DATA_DIR / "images"


def ensure_dirs() -> None:
    """Create the data folders if they don't exist yet."""
    for folder in (DATA_DIR, LOG_DIR, IMAGE_DIR):
        folder.mkdir(parents=True, exist_ok=True)
