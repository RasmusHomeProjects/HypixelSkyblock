"""Tests for Task 6: FastAPI routes, templates, and static assets."""

from fastapi.testclient import TestClient

from app.main import SKILLS, create_app
from app.models import ProfileSummary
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
        "First Dedicated Crop Tool",
        "Melon / Tater Armor",
    ]:
        assert expected in response.text, expected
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


def test_static_stylesheet_is_served():
    client = _client_without_api_key()

    response = client.get("/static/styles.css")

    assert response.status_code == 200
    assert "#0b0f17" in response.text


def test_root_demo_query_param_matches_demo_route():
    client = _client_without_api_key()

    response = client.get("/?demo=1")

    assert response.status_code == 200
    assert "DemoFarmer" in response.text
