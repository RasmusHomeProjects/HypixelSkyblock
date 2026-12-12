"""Tests for Task 6: FastAPI routes, templates, and static assets."""

import json

from fastapi.testclient import TestClient

from app.engine.catalog import load_farming_catalog
from app.engine.farming import evaluate_farming
from app.main import (
    CONTAINER_ICONS,
    SKILLS,
    _build_guides_payload,
    _owned_item_icon_for,
    _pet_icon_for,
    create_app,
)
from app.models import OwnedItem
from app.models import OwnedItem, OwnedPet, ProfileSummary
from app.providers.base import HypixelApiError, PlayerNotFoundError
from app.providers.demo import DemoProfileProvider
from app.providers.hypixel import HypixelAPIProvider

# Track titles as they appear in HTML-escaped responses (Jinja2 autoescape is
# on for .html templates, so "&" is rendered as "&amp;").
TRACK_TITLES_IN_HTML = [
    "Armor",
    "Equipment",
    "Tools &amp; Enchants",
    "Pets",
    "Garden Milestones",
]


class _FakeProvider:
    """Structural stand-in for ProfileProvider: returns a fixed profile or raises."""

    def __init__(self, profile=None, error: Exception | None = None):
        self._profile = profile
        self._error = error

    def get_profile(self, username, profile_id=None, force_refresh=False):
        if self._error is not None:
            raise self._error
        return self._profile


def _client_without_api_key() -> TestClient:
    app = create_app(
        provider=HypixelAPIProvider(api_key=None), api_key_configured=False
    )
    return TestClient(app)


def test_homepage_boots_cleanly_without_api_key():
    client = _client_without_api_key()

    response = client.get("/")

    assert response.status_code == 200
    assert "Demo Profile" in response.text
    assert "HYPIXEL_API_KEY" in response.text
    for _, title in SKILLS:
        assert title in response.text


def test_demo_route_renders_farming_recommendations_and_tracks():
    client = _client_without_api_key()

    response = client.get("/demo")

    assert response.status_code == 200
    for expected in [
        "DemoFarmer",
        "Peach",
        "Ironman",
        "Rabbit Pet",
        "Replenish I",
        "Rancher",
        # Still rendered in Progression Tracks (no longer a top-4 card).
        "First Dedicated Crop Tool",
        # 0.26.1+ armor chain names.
        "Sprout Armor",
        "Tater Armor",
        "Haymaker Armor",
        "Helianthus Armor",
        # Total-Fortune armor copy + locked-card reference FF/hr pill.
        "+100 Farming Fortune",
        "FF/hr",
        # Per-crop summed fortune chips (Task 10) -> pixel-art icons (Task 11).
        "Est. Current Crop Fortune",
        "/static/icons/crops/wheat.svg",
        'alt="Wheat"',
        "161",
        "/static/icons/crops/carrot.svg",
        "156",
    ]:
        assert expected in response.text, expected
    # Task 11: sleek boxless strip — the old boxed chip class must be gone.
    assert "crop-chip" not in response.text
    for track_title in TRACK_TITLES_IN_HTML:
        assert track_title in response.text, track_title


def test_non_farming_tabs_show_not_implemented():
    client = _client_without_api_key()

    for skill in ["mining", "fishing", "combat", "foraging", "enchanting", "alchemy"]:
        response = client.get(f"/tabs/{skill}")
        assert response.status_code == 200, skill
        assert "Not implemented" in response.text, skill

    unknown = client.get("/tabs/unknown")
    assert unknown.status_code == 404


def test_lookup_displays_warnings_and_errors_cleanly():
    # Inventory API disabled -> warning banner, still 200.
    disabled = DemoProfileProvider().get_profile("DemoFarmer")
    disabled.inventory_api_enabled = False
    client = TestClient(
        create_app(provider=_FakeProvider(profile=disabled), api_key_configured=True)
    )
    response = client.get("/lookup?username=TestUser")
    assert response.status_code == 200
    assert "Inventory API" in response.text
    assert "API: Inventory" in response.text

    # Standard (non-Ironman) profile -> informational notice, still 200.
    standard = DemoProfileProvider().get_profile("DemoFarmer")
    standard.game_mode = "normal"
    client = TestClient(
        create_app(provider=_FakeProvider(profile=standard), api_key_configured=True)
    )
    response = client.get("/lookup?username=TestUser")
    assert response.status_code == 200
    assert "Standard profile" in response.text

    # Player not found -> inline error banner, never a 500.
    client = TestClient(
        create_app(
            provider=_FakeProvider(
                error=PlayerNotFoundError("Minecraft player 'Nobody' not found")
            ),
            api_key_configured=True,
        )
    )
    response = client.get("/lookup?username=Nobody")
    assert response.status_code == 200
    assert "not found" in response.text

    # Hypixel API error -> inline error banner, never a 500.
    client = TestClient(
        create_app(
            provider=_FakeProvider(error=HypixelApiError("Hypixel API key rejected")),
            api_key_configured=True,
        )
    )
    response = client.get("/lookup?username=TestUser")
    assert response.status_code == 200
    assert "rejected" in response.text


def test_profile_selector_marks_active_profile_selected():
    # Active profile is the SECOND option on purpose: guards against both the
    # report.profile_id bug (nothing selected) and first-option-wins mistakes.
    profile = DemoProfileProvider().get_profile("DemoFarmer")
    profile.available_profiles = [
        ProfileSummary(
            profile_id="home-normal", cute_name="Home", game_mode="normal", selected=True
        ),
        ProfileSummary(
            profile_id="demo-ironman-peach",
            cute_name="Peach",
            game_mode="ironman",
            selected=False,
        ),
    ]
    client = TestClient(
        create_app(provider=_FakeProvider(profile=profile), api_key_configured=True)
    )

    response = client.get("/lookup?username=TestUser")

    assert response.status_code == 200
    assert '<option value="demo-ironman-peach" selected' in response.text
    assert '<option value="home-normal" selected' not in response.text


def test_api_demo_json_endpoint():
    client = _client_without_api_key()

    response = client.get("/api/demo")

    assert response.status_code == 200
    data = response.json()
    assert data["profile"]["username"] == "DemoFarmer"
    assert len(data["recommendations"]) == 4
    assert len(data["tracks"]) == 5


def test_health_endpoint_returns_ok():
    client = _client_without_api_key()

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_static_stylesheet_is_served():
    client = _client_without_api_key()

    response = client.get("/static/styles.css")

    assert response.status_code == 200
    assert "#0b0f17" in response.text


CROP_ICON_SLUGS = [
    "wheat",
    "carrot",
    "potato",
    "pumpkin",
    "melon",
    "mushroom",
    "cocoa",
    "cactus",
    "sugar_cane",
    "nether_wart",
    "default",
]


def test_crop_icon_svgs_are_served():
    client = _client_without_api_key()

    for slug in CROP_ICON_SLUGS:
        response = client.get(f"/static/icons/crops/{slug}.svg")
        assert response.status_code == 200, slug
        assert response.text.lstrip().startswith("<svg"), slug


def test_root_demo_query_param_matches_demo_route():
    client = _client_without_api_key()

    response = client.get("/?demo=1")

    assert response.status_code == 200
    assert "DemoFarmer" in response.text


def test_demo_renders_demo_mode_banner_and_my_stats_panel():
    client = _client_without_api_key()

    response = client.get("/demo")

    assert response.status_code == 200
    for expected in [
        "Demo Mode",
        "My Stats",
        "Equipped Armor",
        "FARM_ARMOR_HELMET",
        "ADVANCED_GARDENING_HOE",
        "harvesting",
        "1,222,425 XP",
        "Inventory API",
    ]:
        assert expected in response.text, expected


def test_lookup_renders_pets_and_containers_in_my_stats_without_demo_banner():
    profile = DemoProfileProvider().get_profile("RealPlayer")
    profile.username = "RealPlayer"
    profile.pets = [
        OwnedPet(pet_type="RABBIT", tier="UNCOMMON", exp=1.0),
        OwnedPet(pet_type="ELEPHANT", tier="LEGENDARY", exp=2.5),
    ]
    profile.items = [
        *profile.items,
        OwnedItem(
            item_id="MELON_HELMET",
            display_name="Melon Helmet",
            source="wardrobe_contents",
        ),
        OwnedItem(
            item_id="LOTUS_BELT",
            display_name="Lotus Belt",
            source="backpack_0",
        ),
    ]
    client = TestClient(
        create_app(provider=_FakeProvider(profile=profile), api_key_configured=True)
    )

    response = client.get("/lookup?username=RealPlayer")

    assert response.status_code == 200
    assert "Demo Mode" not in response.text
    # The always-rendered farming panel lists every catalog node name
    # (including "Mooshroom Cow Pet"), so the pet-name checks are scoped to
    # the stats panel only.
    stats_panel = response.text[
        response.text.index('id="panel-stats"') : response.text.index(
            'id="panel-placeholder"'
        )
    ]
    assert "Mooshroom" not in stats_panel
    assert "Rabbit" in stats_panel
    assert "Elephant" in stats_panel
    for expected in ["MELON_HELMET", "LOTUS_BELT", "Wardrobe", "Backpacks"]:
        assert expected in response.text, expected


def test_stats_tab_endpoint():
    client = _client_without_api_key()

    response = client.get("/tabs/stats?demo=1")

    assert response.status_code == 200
    assert "FARM_ARMOR_HELMET" in response.text
    assert "Equipped Armor" in response.text


def test_my_stats_tab_matches_farming_tab_visual_language():
    """Slice B: My Stats uses the Farming tab's themed track visual language."""
    profile = DemoProfileProvider().get_profile("RealPlayer")
    profile.username = "RealPlayer"
    profile.pets = [
        OwnedPet(pet_type="RABBIT", tier="UNCOMMON", exp=1.0),
        OwnedPet(pet_type="ELEPHANT", tier="LEGENDARY", exp=2.5),
    ]
    profile.items = [
        *profile.items,
        OwnedItem(
            item_id="MELON_HELMET",
            display_name="Melon Helmet",
            rarity="uncommon",
            source="wardrobe_contents",
        ),
        OwnedItem(
            item_id="LOTUS_BELT",
            display_name="Lotus Belt",
            rarity="epic",
            source="backpack_0",
        ),
    ]
    client = TestClient(
        create_app(provider=_FakeProvider(profile=profile), api_key_configured=True)
    )

    response = client.get("/lookup?username=RealPlayer")

    assert response.status_code == 200
    stats_panel = response.text[
        response.text.index('id="panel-stats"') : response.text.index(
            'id="panel-placeholder"'
        )
    ]

    # A. Profile Overview: featured section head + framed icon medallions.
    assert "Profile Overview" in stats_panel
    assert "section-featured" in stats_panel
    assert "stats-overview-section" in stats_panel
    assert "section-emblem" in stats_panel
    assert "section-hint" in stats_panel
    assert "stat-card-head" in stats_panel
    for icon in [
        "totem_of_undying.png",
        "emerald.png",
        "experience_bottle.png",
        "golden_hoe.png",
        "garden_icon.png",
        "barrel.png",
    ]:
        assert f"/static/icons/recipes/{icon}" in stats_panel, icon

    # B. Pets: themed track section with icon badges, rarity classes & pet icons.
    assert 'data-track-section="pets"' in stats_panel
    assert "track-title-chip" in stats_panel
    assert "track-icon-badge" in stats_panel
    assert "track-divider-line" in stats_panel
    assert "track-progress" in stats_panel
    assert "pet-card-top" in stats_panel
    assert "/static/icons/recipes/rabbit_pet.png" in stats_panel
    assert "/static/icons/recipes/elephant_pet.png" in stats_panel
    assert "rarity-uncommon" in stats_panel
    assert "rarity-legendary" in stats_panel
    assert "Mooshroom" not in stats_panel

    # C. Scanned Items: per-container themed tracks with framed item icons.
    assert "Scanned Items" in stats_panel
    assert 'id="item-filter"' in stats_panel
    assert 'id="stats-filter-empty"' in stats_panel
    for container_id in [
        "inv_armor",
        "equipment_contents",
        "inv_contents",
        "wardrobe_contents",
        "ender_chest_contents",
        "personal_vault_contents",
        "backpack",
    ]:
        assert f'data-container-section="{container_id}"' in stats_panel, container_id
    assert "/static/icons/recipes/haymaker_armor.png" in stats_panel
    assert "/static/icons/recipes/gardening_hoe.png" in stats_panel
    assert "/static/icons/recipes/lotus_equipment.png" in stats_panel
    assert "item-card-top" in stats_panel
    assert "item-card-pills" in stats_panel
    assert "item-rarity-pill" in stats_panel
    assert "rarity-epic" in stats_panel
    # Enchanted scanned items get the craft-enchanted glow.
    assert "craft-enchanted" in stats_panel
    assert "harvesting" in stats_panel

    # Data strings from the pre-redesign tab must survive.
    for expected in [
        "Equipped Armor",
        "FARM_ARMOR_HELMET",
        "ADVANCED_GARDENING_HOE",
        "1,222,425 XP",
        "Inventory API",
        "Wardrobe",
        "Backpacks",
        "MELON_HELMET",
        "LOTUS_BELT",
    ]:
        assert expected in stats_panel, expected


def test_stats_tab_demo_renders_empty_pets_note():
    client = _client_without_api_key()

    response = client.get("/tabs/stats?demo=1")

    assert response.status_code == 200
    assert "No pets detected on this profile." in response.text


def test_build_guides_payload_covers_catalog_and_is_json_safe():
    profile = DemoProfileProvider().get_profile("DemoFarmer")
    catalog = load_farming_catalog()
    report = evaluate_farming(profile, catalog)

    payload = _build_guides_payload(report)

    catalog_ids = {item.id for item in catalog}
    assert len(catalog_ids) == 19
    assert catalog_ids <= set(payload)
    assert {"rabbit_pet", "sprout_armor", "tater_armor"} <= set(payload)
    entry = payload["tater_armor"]
    assert entry["id"] == "tater_armor"
    assert entry["status"] in ("OWNED", "PARTIAL", "NEXT_UP", "LOCKED", "SUPERSEDED")
    assert "guide" in entry
    assert "ironman_how_to" in entry
    json.dumps(payload)  # Must not raise.


def test_container_icons_cover_all_eight_containers():
    assert CONTAINER_ICONS == {
        "inv_armor": "sprout_armor.png",
        "equipment_contents": "lotus_equipment.png",
        "inv_contents": "barrel.png",
        "wardrobe_contents": "armor_stand.png",
        "ender_chest_contents": "ender_chest.png",
        "personal_vault_contents": "iron_block.png",
        "backpack": "bundle.png",
        "other": "nether_star.png",
    }


def test_pet_icon_for_known_and_unknown_pets():
    cases = {
        "RABBIT": "rabbit_pet.png",
        "rabbit": "rabbit_pet.png",
        "ELEPHANT": "elephant_pet.png",
        "MOOSHROOM_COW": "mooshroom_pet.png",
        "BEE": "honeycomb.png",
        "CHICKEN": "feather.png",
        "WOLF": "bone.png",
        "HOUND": "bone.png",
        "ENDERMAN": "ender_pearl.png",
        "ENDERMITE": "ender_pearl.png",
        "ENDER_DRAGON": "ender_pearl.png",
        "BLAZE": "blaze_rod.png",
        "SILVERFISH": "cobblestone.png",
        "ROCK": "cobblestone.png",
        "MITHRIL_GOLEM": "cobblestone.png",
        "ARMADILLO": "cobblestone.png",
        "SQUID": "cod.png",
        "DOLPHIN": "cod.png",
        "BLUE_WHALE": "cod.png",
        "FLYING_FISH": "cod.png",
        "MEGALODON": "cod.png",
        "AMMONITE": "cod.png",
        "GUARDIAN": "prismarine_shard.png",
        "SPIDER": "spider_eye.png",
        "TARANTULA": "spider_eye.png",
        "GHOUL": "rotten_flesh.png",
        "ZOMBIE": "rotten_flesh.png",
        "MAGMA_CUBE": "magma_cream.png",
        "HORSE": "saddle.png",
        "SKELETON_HORSE": "saddle.png",
        "PIG": "saddle.png",
        "MONKEY": "leather.png",
        "OCELOT": "leather.png",
        "TIGER": "leather.png",
        "LION": "leather.png",
        "PARROT": "leather.png",
        "GRIFFIN": "leather.png",
        "BLACK_CAT": "leather.png",
        "BAT": "leather.png",
        "SLIME": "slime_ball.png",
        "SLUG": "slime_ball.png",
        "SHEEP": "wheat.png",
        "COW": "wheat.png",
        "MYSTERY_PET": "egg.png",  # unknown -> egg fallback
    }
    for pet_type, icon in cases.items():
        assert _pet_icon_for(pet_type) == icon, pet_type


def test_owned_item_icon_for_farming_gear():
    cases = {
        "FARM_SUIT_HELMET": "farmhand_armor.png",
        "FARM_ARMOR_CHESTPLATE": "haymaker_armor.png",
        "PUMPKIN_HELMET": "sprout_armor.png",
        "TATER_LEGGINGS": "tater_armor.png",
        "MELON_CHESTPLATE": "tater_armor.png",
        "CROPIE_HELMET": "cropie_armor.png",
        "SQUASH_BOOTS": "squash_armor.png",
        "FERMENTO_HELMET": "fermento_armor.png",
        "HELIANTHUS_CHESTPLATE": "helianthus_armor.png",
        "RANCHERS_BOOTS": "ranchers_boots.png",
        "FARMER_BOOTS": "farmer_boots.png",
        "LOTUS_PANTS": "lotus_equipment.png",
        "PEST_VEST": "pest_vest.png",
        "GARDENING_HOE": "gardening_hoe.png",
        "GARDENING_AXE": "gardening_hoe.png",
        "THEORETICAL_HOE": "crop_tool.png",
        "DICER": "crop_tool.png",
        "FUNGI_CUTTER": "crop_tool.png",
        "CACTUS_KNIFE": "crop_tool.png",
        "COCO_CHOPPER": "crop_tool.png",
    }
    for item_id, icon in cases.items():
        item = OwnedItem(
            item_id=item_id, display_name=item_id.replace("_", " ").title()
        )
        assert _owned_item_icon_for(item) == icon, item_id


def test_owned_item_icon_for_tools_weapons_and_utilities():
    cases = {
        "IRON_PICKAXE": "iron_pickaxe.png",
        "NETHERITE_PICKAXE": "netherite_pickaxe.png",
        "DIAMOND_SWORD": "diamond_sword.png",
        "GOLDEN_SWORD": "golden_sword.png",
        "WOODEN_SWORD": "wooden_sword.png",
        "IRON_BOOTS": "iron_boots.png",
        "CHAINMAIL_CHESTPLATE": "chainmail_chestplate.png",
        "FISHING_ROD": "fishing_rod.png",
        "SKYBLOCK_MENU": "nether_star.png",
        "BOOSTER_COOKIE": "cookie.png",
        "GOD_POTION": "potion.png",
        "GRAPPLING_HOOK": "fishing_rod.png",
        "ASPECT_OF_THE_VOID": "diamond_shovel.png",
        "ASPECT_OF_THE_END": "diamond_sword.png",
        "ENCHANTED_BOOK": "enchanted_book.png",
        "POWER_ORB": "ender_eye.png",
        "COMPOSTER": "composter.png",
        "ABIPHONE": "clock.png",
        "ANIMATED_NECKLACE": "leather.png",
        "ARTIFACT_OF_THE_BLOOD": "totem_of_undying.png",
    }
    for item_id, icon in cases.items():
        item = OwnedItem(
            item_id=item_id, display_name=item_id.replace("_", " ").title()
        )
        assert _owned_item_icon_for(item) == icon, item_id


def test_owned_item_icon_for_crops_ores_blocks_and_fallback():
    cases = {
        "WHEAT": "wheat.png",
        "CARROT_ITEM": "carrot.png",
        "POTATO_ITEM": "potato.png",
        "MELON": "melon_slice.png",
        "PUMPKIN": "pumpkin_block.png",
        "SUGAR_CANE": "sugar_cane.png",
        "INK_SACK:3": "cocoa_beans.png",
        "DIAMOND": "diamond.png",
        "EMERALD": "emerald.png",
        "GOLD_INGOT": "gold_ingot.png",
        "IRON_INGOT": "iron_ingot.png",
        "CRYING_OBSIDIAN": "crying_obsidian.png",
        "ENCHANTED_OBSIDIAN": "obsidian.png",
        "OAK_LOG": "oak_log.png",
        "WATER_BUCKET": "water_bucket.png",
        "WRITABLE_BOOK": "writable_book.png",
        "SLIME_BALL": "slime_ball.png",
        "GHAST_TEAR": "ghast_tear.png",
        "STRING": "string.png",  # must not trip the RING accessory rule
    }
    for item_id, icon in cases.items():
        item = OwnedItem(
            item_id=item_id, display_name=item_id.replace("_", " ").title()
        )
        assert _owned_item_icon_for(item) == icon, item_id

    unknown = OwnedItem(item_id="MYSTERY_GADGET", display_name="Mystery Gadget")
    assert _owned_item_icon_for(unknown) == "nether_star.png"


def test_owned_item_icon_for_real_skyblock_items():
    # Real Hypixel IDs must resolve through prefix/token/keyword rules,
    # not fall through to the nether_star fallback.
    cases = {
        "ADVANCED_GARDENING_HOE": "gardening_hoe.png",
        "LOTUS_BELT": "lotus_equipment.png",
        "LOTUS_CLOAK": "lotus_equipment.png",
        "LOTUS_NECKLACE": "lotus_equipment.png",
        "THEORETICAL_HOE_WHEAT_1": "crop_tool.png",
        "PUMPKIN_DICER": "crop_tool.png",
        "RADIANT_POWER_ORB": "ender_eye.png",
        "JUNGLE_AXE": "golden_axe.png",
        "ROGUE_SWORD": "iron_sword.png",
        "GLACITE_HELMET": "iron_helmet.png",
        "ENDER_CHESTPLATE": "iron_chestplate.png",
        "SMALL_BACKPACK": "bundle.png",
        "ENCHANTED_WHEAT": "wheat.png",
        "ENCHANTED_HAY_BALE": "hay_bale.png",
        "ENCHANTED_CARROT": "carrot.png",
        "ENCHANTED_GOLDEN_CARROT": "golden_carrot.png",
        "ENCHANTED_POTATO": "potato.png",
        "ENCHANTED_BAKED_POTATO": "baked_potato.png",
        "ENCHANTED_PUMPKIN": "pumpkin_block.png",
        "ENCHANTED_MELON": "melon_slice.png",
        "ENCHANTED_SUGAR_CANE": "sugar_cane.png",
        "ENCHANTED_NETHER_STALK": "nether_wart.png",
        "NETHER_WART": "nether_wart.png",
        "SUPER_COMPACTOR_3000": "composter.png",
        "WHEAT_GENERATOR_5": "armor_stand.png",
        "WAND_OF_HEALING": "blaze_rod.png",
        "ABIPHONE_XIII_PRO": "clock.png",
        "DIAMOND_HOE": "crop_tool.png",
        "IRON_HOE": "gardening_hoe.png",
        "ROOKIE_HOE": "crop_tool.png",
        "BASKET_OF_SEEDS": "bundle.png",
        "DRAGON_SHORTBOW": "bow.png",
        "PUMPKIN_BLOCK": "pumpkin_block.png",
        "STRING": "string.png",  # token RING rule must not catch ST-STRING
        "RING_OF_LOVE": "ender_eye.png",
        "MITHRIL_PICKAXE": "diamond_pickaxe.png",
        "GOLDEN_HOE": "golden_hoe.png",
        "NETHERITE_HOE": "netherite_hoe.png",
        "STONE_HOE": "stone_hoe.png",
        "WOODEN_HOE": "wooden_hoe.png",
        "TREECAPITATOR": "golden_axe.png",
        "IRON_AXE": "iron_axe.png",
        "DIAMOND_AXE": "diamond_axe.png",
        "NETHERITE_AXE": "netherite_axe.png",
        "WOODEN_AXE": "wooden_axe.png",
        "STONE_AXE": "stone_axe.png",
        "DIAMOND_SHOVEL": "diamond_shovel.png",
        "IRON_SHOVEL": "iron_shovel.png",
        "SHEARS": "shears.png",
        "ARROW": "arrow.png",
        "BOW": "bow.png",
        "GOLDEN_CARROT": "golden_carrot.png",
        "BAKED_POTATO": "baked_potato.png",
        "HAY_BALE": "hay_bale.png",
        "SUNFLOWER": "sunflower.png",
        "MYCELIUM": "mycelium.png",
        "CROPIE": "cropie.png",
        "SQUASH": "squash.png",
        "FERMENTO": "fermento.png",
        "COPPER_INGOT": "copper_ingot.png",
        "LAPIS_LAZULI": "lapis_lazuli.png",
        "REDSTONE": "redstone.png",
        "COAL": "coal.png",
        "QUARTZ": "quartz.png",
        "AMETHYST_SHARD": "amethyst_shard.png",
        "COBBLESTONE": "cobblestone.png",
        "OAK_LOG": "oak_log.png",
        "LAVA_BUCKET": "lava_bucket.png",
        "BUCKET": "bucket.png",
        "ENDER_PEARL": "ender_pearl.png",
        "ENDER_EYE": "ender_eye.png",
        "BONE": "bone.png",
        "FEATHER": "feather.png",
        "LEATHER": "leather.png",
        "PAPER": "paper.png",
        "BOOK": "book.png",
        "GHAST_TEAR": "ghast_tear.png",
        "MAGMA_CREAM": "magma_cream.png",
        "SPIDER_EYE": "spider_eye.png",
        "ROTTEN_FLESH": "rotten_flesh.png",
        "RAW_RABBIT": "rabbit.png",
        "EGG": "egg.png",
        "APPLE": "apple.png",
        "TORCH": "torch.png",
        "LANTERN": "lantern.png",
        "EXPERIENCE_BOTTLE": "experience_bottle.png",
        "CRAFTING_TABLE": "crafting_table.png",
        "TALISMAN": "totem_of_undying.png",
    }
    for item_id, icon in cases.items():
        item = OwnedItem(
            item_id=item_id, display_name=item_id.replace("_", " ").title()
        )
        assert _owned_item_icon_for(item) == icon, item_id

    unknown = OwnedItem(item_id="TOTALLY_UNKNOWN_THING", display_name="Totally Unknown")
    assert _owned_item_icon_for(unknown) == "nether_star.png"


def test_demo_renders_interactive_guide_drawer_and_track_controls():
    client = _client_without_api_key()

    response = client.get("/demo")

    assert response.status_code == 200
    for expected in [
        'id="guide-drawer"',
        'id="farming-guides-data"',
        'data-guide-id="rabbit_pet"',
        'data-filter="actionable"',
        "Fastest Ironman Method",
        "8x Raw Rabbit",
        "1x Ench. Egg",
    ]:
        assert expected in response.text, expected


def test_recipe_icon_pngs_are_served():
    from pathlib import Path
    import pytest

    if not Path("app/static/icons/recipes/wheat.png").exists():
        pytest.skip("Local Faithful 32x recipe icons not extracted")
    client = _client_without_api_key()
    for name in [
        "wheat.png",
        "carrot.png",
        "rabbit.png",
        "egg.png",
        "rabbit_pet.png",
        "ranchers_boots.png",
        "enchanted_book.png",
        "hay_bale.png",
        "pumpkin_block.png",
        "sprout_armor.png",
    ]:
        response = client.get(f"/static/icons/recipes/{name}")
        assert response.status_code == 200, name
        assert response.content[:8] == b"\x89PNG\r\n\x1a\n", name


def test_vanilla_blocks_and_golem_pets_resolve_icons():
    from app.main import _owned_item_icon_for, _pet_icon_for

    assert _pet_icon_for("GOLEM") == "iron_block.png"
    assert _pet_icon_for("COPPER_GOLEM") == "copper_block.png"
    for item_id, expected in [
        ("DIRT", "dirt.png"),
        ("ENCHANTED_DIRT", "dirt.png"),
        ("STONE", "stone.png"),
        ("SAND", "sand.png"),
        ("GRAVEL", "gravel.png"),
        ("SOUL_SAND", "soul_sand.png"),
        ("ENDER_STONE", "end_stone.png"),
        ("RED_MUSHROOM", "red_mushroom.png"),
        ("CACTUS", "cactus.png"),
        ("SEEDS", "wheat_seeds.png"),
        ("COMPASS", "compass.png"),
        ("FURNACE", "furnace.png"),
    ]:
        assert (
            _owned_item_icon_for(OwnedItem(item_id=item_id, display_name=item_id))
            == expected
        ), item_id
