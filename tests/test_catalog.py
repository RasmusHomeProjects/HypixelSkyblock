"""Tests for the curated farming catalog and schema loader (0.26.1+ chain)."""

import json

import pytest

from app.engine.catalog import DEFAULT_CATALOG_PATH, load_farming_catalog

EXPECTED_IDS = {
    "farmhand_armor",
    "haymaker_armor",
    "sprout_armor",
    "tater_armor",
    "cropie_armor",
    "squash_armor",
    "fermento_armor",
    "helianthus_armor",
    "lotus_equipment",
    "pest_vest",
    "advanced_gardening_tool",
    "replenish_enchant",
    "ranchers_boots",
    "first_crop_tool",
    "rabbit_pet",
    "elephant_pet",
    "mooshroom_cow_pet",
    "unlock_garden",
    "garden_plots_composter",
}

ARMOR_IDS = {
    "farmhand_armor",
    "haymaker_armor",
    "sprout_armor",
    "tater_armor",
    "cropie_armor",
    "squash_armor",
    "fermento_armor",
    "helianthus_armor",
}


def _minimal_entry(item_id: str) -> dict:
    """One minimal valid catalog entry for loader tests."""
    return {
        "id": item_id,
        "name": item_id,
        "track": "milestones",
        "rarity": "common",
        "kind": "milestone",
        "stats_summary": ["test entry"],
        "est_effort_hours": 1.0,
        "ironman_how_to": "Test entry.",
    }


def test_load_farming_catalog_validates_all_tracks_and_entries():
    assert DEFAULT_CATALOG_PATH.name == "farming.json"
    assert DEFAULT_CATALOG_PATH.exists()

    items = load_farming_catalog()

    assert len(items) == 19
    ids = [item.id for item in items]
    assert len(set(ids)) == 19
    assert set(ids) == EXPECTED_IDS
    assert {item.track for item in items} == {
        "armor",
        "equipment",
        "tools",
        "pets",
        "milestones",
    }
    assert {item.id for item in items if item.track == "armor"} == ARMOR_IDS
    assert all(item.est_effort_hours > 0 for item in items)
    assert all(item.stats_summary for item in items)
    assert all(item.ironman_how_to.strip() for item in items)


def test_sprout_and_tater_armor_accept_legacy_aliases():
    items = {item.id: item for item in load_farming_catalog()}

    sprout = items["sprout_armor"]
    sprout_helmet = next(piece for piece in sprout.pieces if piece.slot == "helmet")
    assert "PUMPKIN_HELMET" in sprout_helmet.item_ids
    assert "SPROUT_HELMET" in sprout_helmet.item_ids

    tater = items["tater_armor"]
    assert tater.allow_ranchers_boots is True
    tater_helmet = next(piece for piece in tater.pieces if piece.slot == "helmet")
    assert "MELON_HELMET" in tater_helmet.item_ids
    assert "TATER_HELMET" in tater_helmet.item_ids


def test_lotus_equipment_accepts_pest_vest_substitute_and_pest_vest_replaces_cloak():
    items = {item.id: item for item in load_farming_catalog()}

    lotus = items["lotus_equipment"]
    cloak = next(piece for piece in lotus.pieces if piece.slot == "cloak")
    assert "PEST_VEST" in cloak.substitute_item_ids

    pest_vest = items["pest_vest"]
    assert pest_vest.replaces_item_id == "LOTUS_CLOAK"
    assert pest_vest.replaces_fortune == 5.0


def test_load_farming_catalog_rejects_duplicate_ids(tmp_path):
    catalog_path = tmp_path / "duplicate.json"
    catalog_path.write_text(
        json.dumps([_minimal_entry("dup_id"), _minimal_entry("dup_id")]),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="[Dd]uplicate"):
        load_farming_catalog(catalog_path)


def test_every_catalog_entry_has_complete_ironman_guide():
    items = load_farming_catalog()
    for item in items:
        assert item.guide is not None, item.id
        assert item.guide.where, item.id
        assert len(item.guide.steps) >= 3, item.id
        assert item.guide.fastest_method.strip(), item.id
        assert item.guide.recipe is not None, item.id
        if item.guide.recipe.grid:
            assert len(item.guide.recipe.grid) == 9, item.id
