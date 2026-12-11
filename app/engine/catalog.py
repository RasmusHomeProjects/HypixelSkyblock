"""Loader for the curated Ironman farming catalog JSON."""

import json
from pathlib import Path

from app.models import CatalogItem

DEFAULT_CATALOG_PATH: Path = (
    Path(__file__).resolve().parent.parent / "data" / "farming.json"
)


def load_farming_catalog(path: Path | None = None) -> list[CatalogItem]:
    """Load and validate the farming catalog JSON file.

    Reads UTF-8 JSON from ``path`` (or ``DEFAULT_CATALOG_PATH``), validates
    every entry as a :class:`~app.models.CatalogItem`, and raises
    ``ValueError`` on duplicate entry ids.
    """
    catalog_path = path if path is not None else DEFAULT_CATALOG_PATH
    with catalog_path.open("r", encoding="utf-8") as handle:
        raw_entries = json.load(handle)
    items = [CatalogItem.model_validate(entry) for entry in raw_entries]
    seen_ids: set[str] = set()
    for item in items:
        if item.id in seen_ids:
            raise ValueError(f"Duplicate catalog id: {item.id!r}")
        seen_ids.add(item.id)
    return items
