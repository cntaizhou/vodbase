"""Resolve project names identically in the launcher and Blender."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "artifacts"
LIBRARY = ROOT / "assets" / "bases"


def leaf(name):
    if not re.fullmatch(r"[\w-][\w.-]*", name) or name.endswith("."):
        raise ValueError("请用单个项目名或文件名，不带目录")
    return name


def project_dir(name):
    path = LIBRARY if leaf(name) == "bases" else WORK / name
    folder = path.resolve()
    if folder.parent != path.parent:
        raise ValueError(str(folder))
    return folder
