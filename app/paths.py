from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
PROJECTS = ROOT / "projects"
OUTPUTS = ROOT / "outputs"
WATERMARKS = ROOT / "watermarks"
BACKUPS = ROOT / "backups"
LOGS = ROOT / "logs"
CONFIG = ROOT / "config"
SKILLS = ROOT / "skills"
FONTS = ROOT / "assets" / "fonts"
RUNTIME = ROOT / "runtime"
WEB_DIST = ROOT / "app" / "web" / "dist"
DB_PATH = DATA / "qianmu.sqlite"
LOCAL_MODELS = CONFIG / "models.local.json"
EXAMPLE_MODELS = CONFIG / "models.example.json"
SETTINGS = CONFIG / "settings.local.json"


def ensure_dirs() -> None:
    for path in (DATA, PROJECTS, OUTPUTS, WATERMARKS, BACKUPS, LOGS, CONFIG, RUNTIME, FONTS):
        path.mkdir(parents=True, exist_ok=True)
