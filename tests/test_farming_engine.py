"""Tests for Task 5: farming efficiency & progression engine."""

from app.engine.catalog import load_farming_catalog
from app.engine.farming import evaluate_farming
from app.models import PlayerProfile
from app.providers.demo import DemoProfileProvider

UUID = "00000000-0000-0000-0000-000000000001"


def _profile(**overrides) -> PlayerProfile:
    """Build a minimal profile skeleton with spec-test overrides."""
    base = {
        "username": "TestFarmer",
        "uuid": UUID,
        "profile_id": "test-profile",
        "cute_name": "Test",
        "game_mode": "ironman",
        "skyblock_level": 20,
    }
    base.update(overrides)
    return PlayerProfile(**base)


def _node(report, item_id: str):
    """Find one evaluated node by catalog id across all tracks."""
    for track in report.tracks:
        for node in track.nodes:
            if node.item.id == item_id:
                return node
    raise AssertionError(f"node {item_id!r} not found in report tracks")


def test_demo_farmer_early_game_recommendations():
    profile = DemoProfileProvider().get_profile("DemoFarmer")
    catalog = load_farming_catalog()

    report = evaluate_farming(profile, catalog)

    statuses = {node.item.id: node.status for track in report.tracks for node in track.nodes}
    assert statuses["farm_armor"] == "OWNED"
    assert statuses["advanced_gardening_tool"] == "OWNED"
    assert statuses["unlock_garden"] == "OWNED"
    assert statuses["garden_plots_composter"] == "OWNED"

    melon = _node(report, "melon_armor")
    assert melon.status == "LOCKED"
    assert "Farming 25" in melon.lock_reason

    assert report.estimated_gear_fortune == 50.0

    assert [rec.id for rec in report.recommendations] == [
        "rabbit_pet",
        "replenish_enchant",
        "ranchers_boots",
        "first_crop_tool",
    ]


def test_in_place_armor_upgrade_2_melon_2_cropie():
    profile = _profile(
        farming_level=32,
        garden_unlocked=True,
        garden_level=6,
        items=[
            {"item_id": "MELON_HELMET", "display_name": "Melon Helmet"},
            {"item_id": "MELON_CHESTPLATE", "display_name": "Melon Chestplate"},
            {"item_id": "CROPIE_LEGGINGS", "display_name": "Cropie Leggings"},
            {"item_id": "CROPIE_BOOTS", "display_name": "Cropie Boots"},
        ],
    )

    report = evaluate_farming(profile, load_farming_catalog())

    melon = _node(report, "melon_armor")
    assert melon.status == "OWNED"

    cropie = _node(report, "cropie_armor")
    assert cropie.status == "PARTIAL"
    assert cropie.owned_pieces == 2
    assert cropie.remaining_hours == 3.0
    assert cropie.delta_fortune == 15.0
    assert cropie.efficiency_ff_per_hr == 5.0


def test_ranchers_boots_and_mixed_non_adjacent_armor():
    mixed = _profile(
        farming_level=30,
        garden_unlocked=True,
        garden_level=5,
        items=[
            {"item_id": "FARM_ARMOR_HELMET", "display_name": "Farm Helmet"},
            {"item_id": "FARM_ARMOR_CHESTPLATE", "display_name": "Farm Chestplate"},
            {"item_id": "MELON_LEGGINGS", "display_name": "Melon Leggings"},
            {"item_id": "RANCHERS_BOOTS", "display_name": "Rancher's Boots"},
        ],
    )
    report = evaluate_farming(mixed, load_farming_catalog())

    melon = _node(report, "melon_armor")
    assert melon.status == "PARTIAL"
    assert melon.owned_pieces == 1
    assert melon.remaining_hours == 1.25
    assert melon.delta_fortune == 10.0

    cropie = _node(report, "cropie_armor")
    assert cropie.status == "NEXT_UP"
    assert cropie.owned_pieces == 0
    assert cropie.remaining_hours == 4.5

    ranchers_owned = _profile(
        farming_level=30,
        garden_unlocked=True,
        garden_level=5,
        items=[
            {"item_id": "MELON_HELMET", "display_name": "Melon Helmet"},
            {"item_id": "MELON_CHESTPLATE", "display_name": "Melon Chestplate"},
            {"item_id": "MELON_LEGGINGS", "display_name": "Melon Leggings"},
            {"item_id": "RANCHERS_BOOTS", "display_name": "Rancher's Boots"},
        ],
    )
    report2 = evaluate_farming(ranchers_owned, load_farming_catalog())
    assert _node(report2, "melon_armor").status == "OWNED"


def test_lotus_partial_and_pest_vest_delta():
    catalog = load_farming_catalog()

    partial = _profile(
        garden_unlocked=True,
        items=[
            {"item_id": "LOTUS_NECKLACE", "display_name": "Lotus Necklace"},
            {"item_id": "LOTUS_BELT", "display_name": "Lotus Belt"},
        ],
    )
    report = evaluate_farming(partial, catalog)
    lotus = _node(report, "lotus_equipment")
    assert lotus.status == "PARTIAL"
    assert lotus.owned_pieces == 2
    assert lotus.total_pieces == 4
    assert lotus.delta_fortune == 10.0
    assert lotus.remaining_hours == 0.75

    with_cloak = _profile(
        garden_unlocked=True,
        garden_level=5,
        items=[{"item_id": "LOTUS_CLOAK", "display_name": "Lotus Cloak"}],
    )
    report_cloak = evaluate_farming(with_cloak, catalog)
    vest = _node(report_cloak, "pest_vest")
    assert vest.delta_fortune == 20.0
    assert vest.efficiency_ff_per_hr == 5.0

    without_cloak = _profile(garden_unlocked=True, garden_level=5)
    report_bare = evaluate_farming(without_cloak, catalog)
    vest_bare = _node(report_bare, "pest_vest")
    assert round(25.0 / 4.0, 1) == 6.2
    assert vest_bare.delta_fortune == 25.0
    assert vest_bare.efficiency_ff_per_hr == 6.2

    full = _profile(
        garden_unlocked=True,
        items=[
            {"item_id": "PEST_VEST", "display_name": "Pest Vest"},
            {"item_id": "LOTUS_NECKLACE", "display_name": "Lotus Necklace"},
            {"item_id": "LOTUS_BELT", "display_name": "Lotus Belt"},
            {"item_id": "LOTUS_BRACELET", "display_name": "Lotus Bracelet"},
        ],
    )
    report_full = evaluate_farming(full, catalog)
    assert _node(report_full, "lotus_equipment").status == "OWNED"
    assert report_full.estimated_gear_fortune == 40.0


def test_elephant_supersedes_mooshroom_cow_not_rabbit():
    profile = _profile(
        farming_level=30,
        garden_unlocked=True,
        garden_level=5,
        pets=[{"pet_type": "ELEPHANT", "tier": "LEGENDARY", "exp": 1.0}],
    )

    report = evaluate_farming(profile, load_farming_catalog())

    mooshroom = _node(report, "mooshroom_cow_pet")
    assert mooshroom.status == "SUPERSEDED"
    assert "mooshroom_cow_pet" not in [rec.id for rec in report.recommendations]

    rabbit = _node(report, "rabbit_pet")
    assert rabbit.status == "NEXT_UP"
    assert "rabbit_pet" in [rec.id for rec in report.recommendations]


def test_all_eligible_owned_emits_level_farming_fallback():
    # Everything obtainable at Farming 22 / Garden 6 is owned: full Farm armor,
    # full Lotus set, Pest Vest, Replenish tool, Rancher's Boots, a crop tool,
    # Rabbit + Legendary Elephant pets (Elephant supersedes Mooshroom Cow).
    # Only level-gated armor remains -> level-farming fallback card.
    profile = _profile(
        farming_level=22,
        garden_unlocked=True,
        garden_level=6,
        unlocked_plots=3,
        composter_started=True,
        items=[
            {"item_id": "FARM_ARMOR_HELMET", "display_name": "Farm Helmet"},
            {"item_id": "FARM_ARMOR_CHESTPLATE", "display_name": "Farm Chestplate"},
            {"item_id": "FARM_ARMOR_LEGGINGS", "display_name": "Farm Leggings"},
            {"item_id": "FARM_ARMOR_BOOTS", "display_name": "Farm Boots"},
            {"item_id": "LOTUS_NECKLACE", "display_name": "Lotus Necklace"},
            {"item_id": "LOTUS_CLOAK", "display_name": "Lotus Cloak"},
            {"item_id": "LOTUS_BELT", "display_name": "Lotus Belt"},
            {"item_id": "LOTUS_BRACELET", "display_name": "Lotus Bracelet"},
            {"item_id": "PEST_VEST", "display_name": "Pest Vest"},
            {
                "item_id": "ADVANCED_GARDENING_HOE",
                "display_name": "Advanced Gardening Hoe",
                "enchantments": {"replenish": 1},
            },
            {"item_id": "RANCHERS_BOOTS", "display_name": "Rancher's Boots"},
            {"item_id": "FUNGI_CUTTER", "display_name": "Fungi Cutter"},
        ],
        pets=[
            {"pet_type": "RABBIT", "tier": "UNCOMMON", "exp": 1.0},
            {"pet_type": "ELEPHANT", "tier": "LEGENDARY", "exp": 1.0},
        ],
    )

    report = evaluate_farming(profile, load_farming_catalog())

    assert len(report.recommendations) == 1
    card = report.recommendations[0]
    assert card.id == "level_farming_25"
    assert "Level Farming to 25" in card.name
    assert "+4 Farming Fortune per level" in card.stats_summary
    assert "Melon / Tater Armor (4/4)" in card.stats_summary[1]
