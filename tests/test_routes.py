"""Tests for Task 6: FastAPI routes, templates, and static assets."""

import json

from fastapi.testclient import TestClient

from app.engine.catalog import load_farming_catalog
from app.engine.farming import evaluate_farming
from app.main import SKILLS, _build_guides_payload, create_app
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
