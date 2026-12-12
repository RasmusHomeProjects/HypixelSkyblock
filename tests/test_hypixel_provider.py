"""Tests for Task 3: demo profile provider and Hypixel API profile provider."""

import base64
import gzip
import io
import time

import httpx
import nbtlib
import pytest

from app.models import OwnedPet, ProfileSummary
from app.providers.base import ApiKeyMissingError, HypixelApiError, PlayerNotFoundError
from app.providers.demo import DemoProfileProvider
from app.providers.hypixel import HypixelAPIProvider

MOJANG_PATH = "/users/profiles/minecraft/TestUser"
PROFILES_PATH = "/v2/skyblock/profiles"
GARDEN_PATH = "/v2/skyblock/garden"

PLAYER_UUID = "0123456789abcdef0123456789abcdef"
MOJANG_UUID_DASHED = "01234567-89ab-cdef-0123-456789abcdef"
OTHER_UUID = "ffffffffffffffffffffffffffffffff"

_UNSET = object()


# ---------------------------------------------------------------------------
# NBT helpers (locally duplicated from tests/test_nbt_parser.py so the test
# modules stay independent; tests/ is not a package).
# ---------------------------------------------------------------------------


def _encode_nbt_items(compounds: list[nbtlib.Compound]) -> str:
    """Encode slot compounds as a Hypixel-style Base64(Gzip(NBT)) blob."""
    nbt_file = nbtlib.File({"i": nbtlib.List[nbtlib.Compound](compounds)})
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb") as gz:
        nbt_file.write(gz)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def _item_compound(
    item_id: str,
    *,
    display_name: str | None = None,
    modifier: str | None = None,
    enchantments: dict[str, int] | None = None,
) -> nbtlib.Compound:
    """Build one inventory slot compound with Hypixel-style ExtraAttributes."""
    extra: dict[str, object] = {"id": nbtlib.String(item_id)}
    if modifier is not None:
        extra["modifier"] = nbtlib.String(modifier)
    if enchantments:
        extra["enchantments"] = nbtlib.Compound(
            {name: nbtlib.Int(level) for name, level in enchantments.items()}
        )
    tag: dict[str, object] = {"ExtraAttributes": nbtlib.Compound(extra)}
    if display_name is not None:
        tag["display"] = nbtlib.Compound({"Name": nbtlib.String(display_name)})
    return nbtlib.Compound({"tag": nbtlib.Compound(tag)})


def _member() -> dict:
    """One Hypixel member payload with level, farming XP, pets, and items."""
    return {
        "leveling": {"experience": 3542},  # -> skyblock level 35
        "player_data": {"experience": {"SKILL_FARMING": 1_222_425.0}},  # -> farming 22
        "jacobs_contest": {"perks": {"double_drops": 1}},  # -> Anita Fortune 1
        "pets_data": {
            "pets": [
                {"type": "elephant", "tier": "rare", "exp": 5.0},
                {"exp": 3.0},  # malformed: no type -> skipped
            ]
        },
        "inventory": {
            "inv_contents": {
                "type": 0,
                "data": _encode_nbt_items(
                    [
                        _item_compound(
                            "ADVANCED_GARDING_HOE",
                            display_name="§2Advanced Gardening Hoe",
                            enchantments={"harvesting": 5},
                        )
                    ]
                ),
            },
            "inv_armor": {
                "type": 0,
                "data": _encode_nbt_items([_item_compound("FARM_ARMOR_CHESTPLATE")]),
            },
        },
    }


def _profile(
    *,
    profile_id: str,
    cute_name: str,
    selected: bool,
    game_mode: str | None = "normal",
    member: dict | None = None,
    members: dict | None = None,
) -> dict:
    """One Hypixel profile; game_mode=None omits the key entirely."""
    payload: dict = {
        "profile_id": profile_id,
        "cute_name": cute_name,
        "selected": selected,
        "members": (
            members if members is not None else {PLAYER_UUID: member if member is not None else _member()}
        ),
    }
    if game_mode is not None:
        payload["game_mode"] = game_mode
    return payload


def _garden_payload() -> dict:
    return {
        "success": True,
        "garden": {
            "garden_experience": 1070.0,  # -> garden level 5
            "unlocked_plots_ids": ["plot_1", "plot_2", "plot_3"],
            "crop_upgrade_levels": {"WHEAT": 2, "CARROT_ITEM": 1, "MELON": 1},
            "composter_data": {
                "upgrades": {"compost_capacity": 1024},
                "organic_matter": 250.0,
                "fuel_units": 0,
                "compost_units": 0,
            },
        },
    }


def _build_transport(
    *,
    mojang_status: int = 200,
    mojang_body=_UNSET,
    profiles_status: int = 200,
    profiles_body=_UNSET,
    garden_status: int = 200,
    garden_body=_UNSET,
):
    """MockTransport routing the three provider endpoints; records requests."""
    if mojang_body is _UNSET:
        mojang_body = {"id": MOJANG_UUID_DASHED, "name": "TestUser"}
    if profiles_body is _UNSET:
        profiles_body = {
            "success": True,
            "profiles": [
                _profile(
                    profile_id="ironman",
                    cute_name="Iron",
                    selected=True,
                    game_mode="ironman",
                )
            ],
        }
    if garden_body is _UNSET:
        garden_body = _garden_payload()
    recorded: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        recorded.append(request)
        if request.url.host == "api.mojang.com":
            status, body = mojang_status, mojang_body
        elif request.url.path == PROFILES_PATH:
            status, body = profiles_status, profiles_body
        elif request.url.path == GARDEN_PATH:
            status, body = garden_status, garden_body
        else:
            status, body = 404, None
        if body is None:
            return httpx.Response(status)
        return httpx.Response(status, json=body)

    return httpx.MockTransport(handler), recorded


def _make_provider(transport, api_key: str | None = "test-key", **kwargs) -> HypixelAPIProvider:
    return HypixelAPIProvider(api_key, client=httpx.Client(transport=transport), **kwargs)


def _count(recorded: list[httpx.Request], path: str) -> int:
    return sum(1 for request in recorded if request.url.path == path)


# ---------------------------------------------------------------------------
# 1. Demo profile provider
# ---------------------------------------------------------------------------


def test_demo_profile_provider_returns_early_game_ironman():
    profile = DemoProfileProvider().get_profile("DemoFarmer")

    assert profile.username == "DemoFarmer"
    assert profile.uuid == "00000000000000000000000000000001"
    assert profile.profile_id == "demo-ironman-peach"
    assert profile.cute_name == "Peach"
    assert profile.game_mode == "ironman"
    assert profile.skyblock_level == 35
    assert profile.farming_xp == 1_222_425.0
    assert profile.farming_level == 22
    assert profile.garden_unlocked is True
    assert profile.garden_xp == 570.0
    assert profile.garden_level == 4
    assert profile.unlocked_plots == 3
    assert profile.composter_started is True
    assert profile.inventory_api_enabled is True
    assert profile.pets == []
    assert [item.item_id for item in profile.items] == [
        "FARM_ARMOR_HELMET",
        "FARM_ARMOR_CHESTPLATE",
        "FARM_ARMOR_LEGGINGS",
        "FARM_ARMOR_BOOTS",
        "ADVANCED_GARDENING_HOE",
    ]
    assert all(item.source == "inv_armor" for item in profile.items[:4])
    assert profile.items[4].source == "inv_contents"
    assert profile.items[4].enchantments == {"harvesting": 5}
    assert profile.available_profiles == [
        ProfileSummary(
            profile_id="demo-ironman-peach",
            cute_name="Peach",
            game_mode="ironman",
            selected=True,
        )
    ]


def test_demo_profile_provider_returns_fresh_profiles():
    provider = DemoProfileProvider()
    first = provider.get_profile()
    first.items.clear()
    second = provider.get_profile("DemoFarmer")
    assert len(second.items) == 5


# ---------------------------------------------------------------------------
# 2. Username validation
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("username", ["bad user!", "", "   ", "WayTooLongUsername123"])
def test_invalid_username_raises_without_http_calls(username):
    transport, recorded = _build_transport()
    provider = _make_provider(transport)
    with pytest.raises(PlayerNotFoundError, match="Invalid Minecraft username"):
        provider.get_profile(username)
    assert recorded == []


def test_username_validation_runs_before_api_key_check():
    transport, recorded = _build_transport()
    provider = _make_provider(transport, api_key=None)
    with pytest.raises(PlayerNotFoundError):
        provider.get_profile("bad user!")
    assert recorded == []


def test_username_is_stripped_before_lookup():
    transport, recorded = _build_transport()
    provider = _make_provider(transport)
    profile = provider.get_profile("  TestUser  ")
    assert profile.username == "TestUser"
    assert recorded[0].url.path == MOJANG_PATH


# ---------------------------------------------------------------------------
# 3. Missing API key
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("api_key", [None, "", "   "])
def test_missing_api_key_raises(api_key):
    transport, recorded = _build_transport()
    provider = _make_provider(transport, api_key=api_key)
    with pytest.raises(ApiKeyMissingError, match="HYPIXEL_API_KEY"):
        provider.get_profile("TestUser")
    assert recorded == []


# ---------------------------------------------------------------------------
# 4. Full Ironman + Garden import
# ---------------------------------------------------------------------------


def test_full_profile_import_selects_ironman_and_decodes_everything():
    profiles_body = {
        "success": True,
        "profiles": [
            _profile(
                profile_id="normal-home",
                cute_name="Normal Home",
                selected=True,
                game_mode=None,  # Hypixel omits game_mode on Standard profiles
            ),
            _profile(
                profile_id="ironman-farm",
                cute_name="Ironman Farm",
                selected=False,
                game_mode="ironman",
            ),
            _profile(
                profile_id="stranger",
                cute_name="Stranger",
                selected=False,
                game_mode="ironman",
                members={OTHER_UUID: {"leveling": {"experience": 0}}},
            ),
        ],
    }
    transport, recorded = _build_transport(profiles_body=profiles_body)
    provider = _make_provider(transport)

    profile = provider.get_profile("TestUser")

    assert profile.username == "TestUser"
    assert profile.uuid == PLAYER_UUID
    assert profile.profile_id == "ironman-farm"
    assert profile.cute_name == "Ironman Farm"
    assert profile.game_mode == "ironman"
    assert profile.skyblock_level == 35
    assert profile.farming_xp == 1_222_425.0
    assert profile.farming_level == 22
    assert profile.inventory_api_enabled is True

    summaries = {summary.profile_id: summary for summary in profile.available_profiles}
    assert set(summaries) == {"normal-home", "ironman-farm"}
    assert summaries["normal-home"].game_mode == "normal"
    assert summaries["normal-home"].selected is True
    assert summaries["ironman-farm"].selected is False

    assert profile.garden_unlocked is True
    assert profile.garden_xp == 1070.0
    assert profile.garden_level == 5
    assert profile.unlocked_plots == 3
    assert profile.composter_started is True
    assert profile.anita_fortune_level == 1
    assert profile.garden_crop_upgrades == {"WHEAT": 2, "CARROT_ITEM": 1, "MELON": 1}

    assert profile.pets == [OwnedPet(pet_type="ELEPHANT", tier="RARE", exp=5.0)]

    items = {item.item_id: item for item in profile.items}
    assert set(items) == {"ADVANCED_GARDING_HOE", "FARM_ARMOR_CHESTPLATE"}
    assert items["ADVANCED_GARDING_HOE"].display_name == "Advanced Gardening Hoe"
    assert items["ADVANCED_GARDING_HOE"].enchantments == {"harvesting": 5}
    assert items["ADVANCED_GARDING_HOE"].source == "inv_contents"
    assert items["FARM_ARMOR_CHESTPLATE"].source == "inv_armor"

    assert recorded[0].url.host == "api.mojang.com"
    assert recorded[0].url.path == MOJANG_PATH
    assert recorded[0].headers.get("API-Key") is None
    profiles_request = next(r for r in recorded if r.url.path == PROFILES_PATH)
    assert profiles_request.headers.get("API-Key") == "test-key"
    assert profiles_request.url.params.get("uuid") == PLAYER_UUID
    garden_request = next(r for r in recorded if r.url.path == GARDEN_PATH)
    assert garden_request.headers.get("API-Key") == "test-key"
    assert garden_request.url.params.get("profile") == "ironman-farm"


def test_explicit_null_experience_fields_default_to_zero():
    member = {
        "leveling": {"experience": None},
        "player_data": {"experience": None},
    }
    profiles_body = {
        "success": True,
        "profiles": [
            _profile(profile_id="nulls", cute_name="Nulls", selected=True, member=member)
        ],
    }
    transport, _ = _build_transport(profiles_body=profiles_body)
    provider = _make_provider(transport)

    profile = provider.get_profile("TestUser")

    assert profile.skyblock_level == 0
    assert profile.farming_xp == 0.0
    assert profile.farming_level == 0


# ---------------------------------------------------------------------------
# 5. Garden 404 / null garden degrade safely
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "garden_status,garden_body",
    [(404, None), (200, {"success": True, "garden": None})],
    ids=["status-404", "null-garden"],
)
def test_garden_unavailable_degrades_to_defaults(garden_status, garden_body):
    transport, _ = _build_transport(garden_status=garden_status, garden_body=garden_body)
    provider = _make_provider(transport)

    profile = provider.get_profile("TestUser")

    assert profile.username == "TestUser"
    assert profile.profile_id == "ironman"
    assert profile.garden_unlocked is False
    assert profile.garden_xp == 0.0
    assert profile.garden_level == 0
    assert profile.unlocked_plots == 0
    assert profile.composter_started is False
    assert profile.garden_crop_upgrades == {}
    assert len(profile.items) == 2


def test_anita_fortune_defaults_to_zero_when_absent_or_invalid():
    # No jacobs_contest key at all -> 0.
    transport, _ = _build_transport(
        profiles_body={
            "success": True,
            "profiles": [
                _profile(
                    profile_id="p",
                    cute_name="P",
                    selected=True,
                    member={"leveling": {"experience": 0}},
                )
            ],
        }
    )
    profile = _make_provider(transport).get_profile("TestUser")
    assert profile.anita_fortune_level == 0

    # Invalid double_drops value -> 0.
    transport2, _ = _build_transport(
        profiles_body={
            "success": True,
            "profiles": [
                _profile(
                    profile_id="p",
                    cute_name="P",
                    selected=True,
                    member={
                        "leveling": {"experience": 0},
                        "jacobs_contest": {"perks": {"double_drops": "abc"}},
                    },
                )
            ],
        }
    )
    profile2 = _make_provider(transport2).get_profile("TestUser")
    assert profile2.anita_fortune_level == 0


def test_garden_crop_upgrades_parse_valid_and_ignore_malformed():
    garden_body = {
        "success": True,
        "garden": {
            "garden_experience": 0.0,
            "crop_upgrade_levels": {
                "WHEAT": "2",  # valid numeric string -> 2
                "CARROT_ITEM": "abc",  # malformed -> ignored
                "POTATO_ITEM": None,  # malformed -> ignored
                "melon": 1,  # lowercase key -> uppercased
            },
        },
    }
    transport, _ = _build_transport(garden_body=garden_body)
    profile = _make_provider(transport).get_profile("TestUser")

    assert profile.garden_crop_upgrades == {"WHEAT": 2, "MELON": 1}


# ---------------------------------------------------------------------------
# 6. Caching
# ---------------------------------------------------------------------------


def test_cache_hit_and_force_refresh():
    transport, recorded = _build_transport()
    provider = _make_provider(transport)

    first = provider.get_profile("TestUser")
    assert _count(recorded, PROFILES_PATH) == 1
    second = provider.get_profile("TestUser")
    assert _count(recorded, PROFILES_PATH) == 1
    assert _count(recorded, GARDEN_PATH) == 1
    assert second.profile_id == first.profile_id
    third = provider.get_profile("TestUser", force_refresh=True)
    assert _count(recorded, PROFILES_PATH) == 2
    assert _count(recorded, GARDEN_PATH) == 2
    assert third.profile_id == first.profile_id


def test_cache_hit_returns_independent_copy():
    transport, recorded = _build_transport()
    provider = _make_provider(transport)

    first = provider.get_profile("TestUser")
    first.items.clear()
    first.available_profiles.clear()

    second = provider.get_profile("TestUser")
    assert _count(recorded, PROFILES_PATH) == 1
    assert len(second.items) == 2
    assert len(second.available_profiles) == 1


def test_cache_expires_after_ttl(monkeypatch):
    transport, recorded = _build_transport()
    clock = {"now": 1_000_000.0}
    monkeypatch.setattr(time, "monotonic", lambda: clock["now"])
    provider = _make_provider(transport, cache_ttl_seconds=60)

    provider.get_profile("TestUser")
    assert _count(recorded, PROFILES_PATH) == 1
    clock["now"] += 30
    provider.get_profile("TestUser")
    assert _count(recorded, PROFILES_PATH) == 1
    clock["now"] += 31
    provider.get_profile("TestUser")
    assert _count(recorded, PROFILES_PATH) == 2


# ---------------------------------------------------------------------------
# 7. Error mapping
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("status", [404, 204], ids=["mojang-404", "mojang-204"])
def test_mojang_missing_player_maps_to_player_not_found(status):
    transport, _ = _build_transport(mojang_status=status)
    provider = _make_provider(transport)
    with pytest.raises(PlayerNotFoundError, match="not found"):
        provider.get_profile("TestUser")


def test_hypixel_403_maps_to_api_error():
    transport, _ = _build_transport(profiles_status=403)
    provider = _make_provider(transport)
    with pytest.raises(HypixelApiError, match="rejected|expire"):
        provider.get_profile("TestUser")


def test_hypixel_429_maps_to_rate_limit_error():
    transport, _ = _build_transport(profiles_status=429)
    provider = _make_provider(transport)
    with pytest.raises(HypixelApiError, match="rate limit"):
        provider.get_profile("TestUser")


def test_empty_profiles_maps_to_api_error():
    transport, _ = _build_transport(profiles_body={"success": True, "profiles": []})
    provider = _make_provider(transport)
    with pytest.raises(HypixelApiError, match="No SkyBlock profiles"):
        provider.get_profile("TestUser")


# ---------------------------------------------------------------------------
# Profile selection rules
# ---------------------------------------------------------------------------


def test_explicit_profile_id_selects_matching_profile():
    profiles_body = {
        "success": True,
        "profiles": [
            _profile(profile_id="a", cute_name="A", selected=True, game_mode="normal"),
            _profile(profile_id="b", cute_name="B", selected=False, game_mode="ironman"),
        ],
    }
    transport, _ = _build_transport(profiles_body=profiles_body)
    provider = _make_provider(transport)

    profile = provider.get_profile("TestUser", profile_id="b")

    assert profile.profile_id == "b"
    assert profile.game_mode == "ironman"


def test_unknown_profile_id_raises():
    transport, _ = _build_transport()
    provider = _make_provider(transport)
    with pytest.raises(HypixelApiError, match="Profile 'nope' not found"):
        provider.get_profile("TestUser", profile_id="nope")


def test_selection_falls_back_to_selected_normal_profile():
    profiles_body = {
        "success": True,
        "profiles": [
            _profile(profile_id="first", cute_name="First", selected=False, game_mode="normal"),
            _profile(profile_id="chosen", cute_name="Chosen", selected=True, game_mode="normal"),
        ],
    }
    transport, _ = _build_transport(profiles_body=profiles_body)
    provider = _make_provider(transport)

    profile = provider.get_profile("TestUser")

    assert profile.profile_id == "chosen"


def test_selection_falls_back_to_first_profile():
    profiles_body = {
        "success": True,
        "profiles": [
            _profile(profile_id="first", cute_name="First", selected=False, game_mode="normal"),
            _profile(profile_id="second", cute_name="Second", selected=False, game_mode="bingos"),
        ],
    }
    transport, _ = _build_transport(profiles_body=profiles_body)
    provider = _make_provider(transport)

    profile = provider.get_profile("TestUser")

    assert profile.profile_id == "first"
