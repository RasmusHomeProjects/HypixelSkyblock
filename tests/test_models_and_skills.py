"""Tests for Task 1: settings defaults, model defaults, and skill XP tables."""

import pytest
from pydantic import ValidationError

from app.config import Settings
from app.engine.skills import farming_xp_to_level, garden_xp_to_level
from app.models import GuideData, PlayerProfile, RecipeSpec


class TestSettings:
    def test_defaults_when_api_key_env_unset(self, monkeypatch):
        monkeypatch.delenv("HYPIXEL_API_KEY", raising=False)
        monkeypatch.delenv("CACHE_TTL_SECONDS", raising=False)
        settings = Settings(_env_file=None)
        assert settings.hypixel_api_key is None
        assert settings.cache_ttl_seconds == 120

    def test_defaults_when_api_key_env_blank(self, monkeypatch):
        monkeypatch.setenv("HYPIXEL_API_KEY", "")
        monkeypatch.delenv("CACHE_TTL_SECONDS", raising=False)
        settings = Settings(_env_file=None)
        assert settings.hypixel_api_key is None
        assert settings.cache_ttl_seconds == 120

    def test_defaults_when_api_key_env_whitespace_only(self, monkeypatch):
        monkeypatch.setenv("HYPIXEL_API_KEY", "   ")
        monkeypatch.delenv("CACHE_TTL_SECONDS", raising=False)
        settings = Settings(_env_file=None)
        assert settings.hypixel_api_key is None


FARMING_LEVEL_CASES = [
    (-10, 0),
    (0, 0),
    (49, 0),
    (50, 1),
    (3_022_425, 25),
    (8_022_425, 30),
    (15_522_425, 35),
    (25_522_425, 40),
    (38_072_425, 45),
    (55_172_425, 50),
    (79_672_425, 55),
    (111_672_425, 60),
    (999_999_999, 60),
]


@pytest.mark.parametrize("xp,expected_level", FARMING_LEVEL_CASES)
def test_farming_xp_to_level(xp, expected_level):
    assert farming_xp_to_level(xp) == expected_level


GARDEN_LEVEL_CASES = [
    (-5, 0),
    (0, 0),
    (69, 0),
    (70, 1),
    (570, 4),
    (1_070, 5),
    (70_070, 15),
    (100_000_000, 15),
]


@pytest.mark.parametrize("xp,expected_level", GARDEN_LEVEL_CASES)
def test_garden_xp_to_level(xp, expected_level):
    assert garden_xp_to_level(xp) == expected_level


class TestPlayerProfileDefaults:
    def test_defaults(self):
        profile = PlayerProfile(
            username="ironman",
            uuid="00000000-0000-0000-0000-000000000000",
            profile_id="profile-0",
            cute_name="My Ironman Profile",
        )
        assert profile.game_mode == "normal"
        assert profile.inventory_api_enabled is True
        assert profile.items == []


class TestGuideSchema:
    def test_recipe_spec_accepts_valid_grid(self):
        spec = RecipeSpec(
            kind="crafting_grid",
            title="Haymaker Helmet",
            grid=["A", "", "B", "", "", "", "", "", ""],
        )
        assert len(spec.grid) == 9
        assert spec.output is None
        assert spec.costs == []

    def test_recipe_spec_rejects_invalid_grid_length(self):
        with pytest.raises(ValidationError):
            RecipeSpec(kind="crafting_grid", title="Bad", grid=["a", "b", "c", "d"])

    def test_guide_data_defaults_cleanly(self):
        guide = GuideData()
        assert guide.where == []
        assert guide.steps == []
        assert guide.fastest_method == ""
        assert guide.recipe is None
