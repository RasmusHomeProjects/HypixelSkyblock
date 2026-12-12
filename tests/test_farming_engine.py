"""Tests for the farming efficiency & progression engine (0.26.1+ armor chain)."""

from app.engine.catalog import load_farming_catalog
from app.engine.farming import _build_recommendations, evaluate_farming
from app.models import EvaluatedNode, PlayerProfile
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
    assert statuses["farmhand_armor"] == "OWNED"
    assert statuses["haymaker_armor"] == "OWNED"
    assert statuses["advanced_gardening_tool"] == "OWNED"
    assert statuses["unlock_garden"] == "OWNED"
    assert statuses["garden_plots_composter"] == "OWNED"

    tater = _node(report, "tater_armor")
    assert tater.status == "LOCKED"
    assert "Farming 25" in tater.lock_reason

    assert report.estimated_gear_fortune == 50.0

    # Sprout Armor (+20 FF / 1.0h = 20.0 FF/hr) beats first_crop_tool's
    # 15.0 FF/hr for the last fortune slot after the three essentials.
    assert [rec.id for rec in report.recommendations] == [
        "rabbit_pet",
        "replenish_enchant",
        "ranchers_boots",
        "sprout_armor",
    ]


def test_sprout_armor_marks_farmhand_and_haymaker_owned():
    profile = _profile(
        farming_level=18,
        # Garden unlocked so Farming 25 is the binding tater gate (the engine
        # reports the garden prerequisite before the level prerequisite).
        garden_unlocked=True,
        items=[
            {"item_id": "PUMPKIN_HELMET", "display_name": "Pumpkin Helmet"},
            {"item_id": "PUMPKIN_CHESTPLATE", "display_name": "Pumpkin Chestplate"},
            {"item_id": "PUMPKIN_LEGGINGS", "display_name": "Pumpkin Leggings"},
            {"item_id": "PUMPKIN_BOOTS", "display_name": "Pumpkin Boots"},
        ],
    )

    report = evaluate_farming(profile, load_farming_catalog())

    statuses = {node.item.id: node.status for track in report.tracks for node in track.nodes}
    assert statuses["farmhand_armor"] == "OWNED"
    assert statuses["haymaker_armor"] == "OWNED"
    assert statuses["sprout_armor"] == "OWNED"

    tater = _node(report, "tater_armor")
    assert tater.status == "LOCKED"
    assert "Farming 25" in tater.lock_reason
    # Locked cards still compute a reference FF/hr pill.
    assert tater.delta_fortune == 40.0
    assert tater.remaining_hours == 2.5
    assert tater.efficiency_ff_per_hr == 16.0

    assert report.estimated_gear_fortune == 60.0

    rec_ids = [rec.id for rec in report.recommendations]
    assert "farmhand_armor" not in rec_ids
    assert "haymaker_armor" not in rec_ids


def test_in_place_armor_upgrade_2_tater_2_cropie():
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

    tater = _node(report, "tater_armor")
    assert tater.status == "OWNED"

    cropie = _node(report, "cropie_armor")
    assert cropie.status == "PARTIAL"
    assert cropie.owned_pieces == 2
    assert cropie.remaining_hours == 3.0
    assert cropie.delta_fortune == 20.0
    assert cropie.efficiency_ff_per_hr == 6.7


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

    tater = _node(report, "tater_armor")
    assert tater.status == "PARTIAL"
    assert tater.owned_pieces == 1
    assert tater.remaining_hours == 1.25
    assert tater.delta_fortune == 30.0
    assert tater.efficiency_ff_per_hr == 24.0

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
    assert _node(report2, "tater_armor").status == "OWNED"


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
    # Everything obtainable at Farming 22 / Garden 6 is owned: Farm (Haymaker)
    # armor, full Sprout set, full Lotus set, Pest Vest, Replenish tool,
    # Rancher's Boots, a crop tool, Rabbit + Legendary Elephant pets.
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
            {"item_id": "PUMPKIN_HELMET", "display_name": "Pumpkin Helmet"},
            {"item_id": "PUMPKIN_CHESTPLATE", "display_name": "Pumpkin Chestplate"},
            {"item_id": "PUMPKIN_LEGGINGS", "display_name": "Pumpkin Leggings"},
            {"item_id": "PUMPKIN_BOOTS", "display_name": "Pumpkin Boots"},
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
    assert "Tater Armor (4/4)" in card.stats_summary[1]


def test_crop_fortunes_sum_global_and_crop_upgrades():
    profile = DemoProfileProvider().get_profile("DemoFarmer")
    catalog = load_farming_catalog()

    report = evaluate_farming(profile, catalog)

    # Sanity: base = Farming 88 (22*4) + Plots 9 (3*3) + Anita 4 (1*4)
    #          + Gear 50 = 151.
    assert report.estimated_gear_fortune == 50.0
    assert len(report.crop_fortunes) == 10
    crops = {crop.crop_key: crop for crop in report.crop_fortunes}
    assert crops["WHEAT"].name == "Wheat"
    assert crops["WHEAT"].upgrade_level == 2
    assert crops["WHEAT"].total_fortune == 161  # 151 + 2*5
    assert crops["CARROT_ITEM"].total_fortune == 156  # 151 + 1*5
    assert crops["POTATO_ITEM"].total_fortune == 151  # no upgrade
    assert crops["MELON"].total_fortune == 156
    assert crops["WHEAT"].icon == "wheat"
    assert crops["INK_SACK:3"].icon == "cocoa"
    assert crops["NETHER_STALK"].icon == "nether_wart"
    assert crops["WHEAT"].breakdown == (
        "Farming +88 · Plots +9 · Anita +4 · Gear +50 · Upgrade T2 +10"
    )

    # Extra Greenhouse crop keys are appended (sorted by key), +5 FF per tier.
    profile.garden_crop_upgrades = {**profile.garden_crop_upgrades, "MOONFLOWER": 3}
    report2 = evaluate_farming(profile, catalog)

    assert len(report2.crop_fortunes) == 11
    moonflower = report2.crop_fortunes[-1]
    assert moonflower.crop_key == "MOONFLOWER"
    assert moonflower.name == "Moonflower"
    assert moonflower.upgrade_level == 3
    assert moonflower.total_fortune == 166  # 151 + 3*5
    assert moonflower.icon == "default"


def test_track_progress_counts_for_demo():
    profile = DemoProfileProvider().get_profile("DemoFarmer")
    catalog = load_farming_catalog()

    report = evaluate_farming(profile, catalog)

    by_track_id = {track.track_id: track for track in report.tracks}
    armor = by_track_id["armor"]
    assert armor.total_count == 8
    assert armor.owned_count == 2
    milestones = by_track_id["milestones"]
    assert milestones.total_count == 2
    assert milestones.owned_count == 2
    for track in report.tracks:
        assert track.total_count == len(track.nodes)
        assert track.owned_count == sum(
            1 for n in track.nodes if n.status in ("OWNED", "SUPERSEDED")
        )


def test_level_gate_fallback_recommendation_carries_guide():
    catalog = load_farming_catalog()
    tater = next(item for item in catalog if item.id == "tater_armor")
    node = EvaluatedNode(item=tater, status="LOCKED")
    profile = _profile(farming_level=22, garden_unlocked=True)

    recommendations = _build_recommendations(profile, [node])

    assert len(recommendations) == 1
    card = recommendations[0]
    assert card.id == "level_farming_25"
    assert card.guide is not None
    assert card.guide.where == ["The Garden"]
    assert card.guide.steps
    assert card.guide.fastest_method
    assert card.guide.recipe is not None
    assert card.guide.recipe.kind == "milestone"
