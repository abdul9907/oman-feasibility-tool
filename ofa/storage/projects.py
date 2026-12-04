"""Save and reopen assessments as JSON files (portable; also downloadable/uploadable)."""
from __future__ import annotations

import json
import re
from pathlib import Path

from ..models import Project

ROOT = Path(__file__).resolve().parents[2]
STORE = ROOT / "data_store" / "projects"
SAMPLES = ROOT / "samples"


def _slug(name: str) -> str:
    return re.sub(r"[^a-zA-Z0-9]+", "_", name).strip("_").lower() or "project"


def save(p: Project, folder: Path = STORE) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{_slug(p.meta.name)}.json"
    path.write_text(p.to_json(), encoding="utf-8")
    return path


def load(path: Path | str) -> Project:
    return Project.from_json(Path(path).read_text(encoding="utf-8"))


def list_saved(folder: Path = STORE) -> list[dict]:
    if not folder.exists():
        return []
    out = []
    for f in sorted(folder.glob("*.json")):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
            out.append({"path": f, "name": d["meta"]["name"], "product": d["meta"].get("product", ""),
                        "modified": d["meta"].get("modified", "")})
        except (json.JSONDecodeError, KeyError):
            continue
    return out


def list_samples() -> list[dict]:
    return list_saved(SAMPLES)
