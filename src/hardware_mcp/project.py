"""Project files: one YAML file that names the board and the parts.

    name: greenhouse
    board: esp32-s3-devkitc-1
    parts: [sht4x, ld2410, relay]
    catalog_dirs: [./catalog]       # optional: your own parts/ and boards/ folders
    custom_parts: [...]             # optional: parts described inline (same fields as a part file)

Relative ``catalog_dirs`` are resolved from the project file's folder.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from .catalog import Catalog, CatalogError, Part, builtin

KEYS = {"name", "board", "parts", "catalog_dirs", "custom_parts"}


@dataclass
class Project:
    name: str
    board: str
    parts: list[str]
    catalog: Catalog


def slug(name: str) -> str:
    """ESPHome device names: lower-case letters, digits and hyphens."""
    s = re.sub(r"[^a-z0-9-]+", "-", name.lower()).strip("-")
    return s or "hardware-project"


def build_catalog(
    catalog_dirs: list[str | Path] | None = None,
    custom_parts: list[Any] | None = None,
    base: Path | None = None,
    where: str = "custom",
) -> Catalog:
    cat = builtin()
    if catalog_dirs:
        cat = cat.with_dirs(
            [
                base / d if base is not None and not Path(d).is_absolute() else d
                for d in catalog_dirs
            ]
        )
    if custom_parts:
        try:
            parts = [p if isinstance(p, Part) else Part.model_validate(p) for p in custom_parts]
        except ValidationError as exc:
            raise CatalogError(f"{where}: invalid custom part: {exc}") from exc
        cat = cat.with_parts(parts, where=where)
    return cat


def load_project(path: str | Path) -> Project:
    p = Path(path)
    if not p.is_file():
        raise CatalogError(f"Project file not found: {p}")
    data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        raise CatalogError(f"{p}: a project file is a mapping with board: and parts:")
    unknown = set(data) - KEYS
    if unknown:
        raise CatalogError(f"{p}: unknown keys {sorted(unknown)}; expected {sorted(KEYS)}")
    if not data.get("board") or not data.get("parts"):
        raise CatalogError(f"{p}: needs board: and a list of parts:")
    catalog = build_catalog(
        data.get("catalog_dirs"), data.get("custom_parts"), base=p.parent, where=str(p)
    )
    return Project(
        name=str(data.get("name") or p.stem),
        board=str(data["board"]),
        parts=[str(x) for x in data["parts"]],
        catalog=catalog,
    )
