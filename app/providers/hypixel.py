"""Hypixel API profile provider with an in-memory TTL cache."""

import re
import time

import httpx

from app.engine.skills import farming_xp_to_level, garden_xp_to_level
from app.models import OwnedPet, PlayerProfile, ProfileSummary
from app.providers.base import ApiKeyMissingError, HypixelApiError, PlayerNotFoundError
from app.providers.nbt_parser import extract_member_items

MOJANG_PROFILE_URL = "https://api.mojang.com/users/profiles/minecraft/{username}"
HYPIXEL_PROFILES_URL = "https://api.hypixel.net/v2/skyblock/profiles"
HYPIXEL_GARDEN_URL = "https://api.hypixel.net/v2/skyblock/garden"

_USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_]{1,16}$")

_KEY_REJECTED_MESSAGE = "Hypixel API key rejected (Development keys expire after 24 hours)."
_RATE_LIMIT_MESSAGE = "Hypixel API rate limit exceeded. Please wait and try again."


class HypixelAPIProvider:
    """Resolves player profiles from the Mojang and Hypixel v2 APIs.

    Implements :class:`app.providers.base.ProfileProvider`. Results are
    cached in memory per ``(lowercased username, profile_id)`` key for
    ``cache_ttl_seconds``; ``force_refresh`` bypasses the cache read.
    """

    def __init__(
        self,
        api_key: str | None,
        cache_ttl_seconds: int = 120,
        client: httpx.Client | None = None,
    ) -> None:
        cleaned_key = api_key.strip() if api_key else ""
        self._api_key: str | None = cleaned_key or None
        self._cache_ttl_seconds = cache_ttl_seconds
        self._client = client if client is not None else httpx.Client(timeout=10.0)
        self._cache: dict[tuple[str, str], tuple[float, PlayerProfile]] = {}

    def get_profile(
        self,
        username: str,
        profile_id: str | None = None,
        force_refresh: bool = False,
    ) -> PlayerProfile:
        cleaned = username.strip()
        if not _USERNAME_PATTERN.match(cleaned):
            raise PlayerNotFoundError(f"Invalid Minecraft username: {username!r}")
        if not self._api_key:
            raise ApiKeyMissingError("HYPIXEL_API_KEY is not configured in .env")

        cache_key = (cleaned.lower(), profile_id or "")
        if not force_refresh:
            cached = self._cache.get(cache_key)
            if cached is not None:
                timestamp, cached_profile = cached
                if time.monotonic() - timestamp <= self._cache_ttl_seconds:
                    return cached_profile.model_copy(deep=True)
                del self._cache[cache_key]

        uuid, display_username = self._resolve_uuid(cleaned)
        profiles = self._fetch_profiles(uuid, display_username)
        target = self._select_profile(profiles, profile_id)

        available_profiles = [
            ProfileSummary(
                profile_id=str(profile.get("profile_id") or ""),
                cute_name=str(profile.get("cute_name") or ""),
                game_mode=profile.get("game_mode") or "normal",
                selected=bool(profile.get("selected")),
            )
            for profile in profiles
        ]

        member = target["members"][uuid]
        if not isinstance(member, dict):
            raise HypixelApiError(
                f"Malformed member data in profile '{target.get('profile_id')}'."
            )

        items, inventory_api_enabled = extract_member_items(member)

        leveling = member.get("leveling") or {}
        skyblock_level = int((leveling.get("experience") or 0) // 100)

        farming_raw = ((member.get("player_data") or {}).get("experience") or {}).get(
            "SKILL_FARMING"
        )
        if farming_raw is None:
            farming_raw = member.get("experience_skill_farming", 0.0)
        try:
            farming_xp = float(farming_raw)
        except (TypeError, ValueError):
            farming_xp = 0.0
        farming_level = farming_xp_to_level(farming_xp)

        pets = self._parse_pets(member)
        anita_fortune_level = self._parse_anita_fortune(member)

        (
            garden_unlocked,
            garden_xp,
            garden_level,
            unlocked_plots,
            composter_started,
            garden_crop_upgrades,
        ) = self._fetch_garden(str(target.get("profile_id") or ""))

        profile = PlayerProfile(
            username=display_username,
            uuid=uuid,
            profile_id=str(target.get("profile_id") or ""),
            cute_name=str(target.get("cute_name") or ""),
            game_mode=target.get("game_mode") or "normal",
            skyblock_level=skyblock_level,
            farming_xp=farming_xp,
            farming_level=farming_level,
            garden_unlocked=garden_unlocked,
            garden_xp=garden_xp,
            garden_level=garden_level,
            unlocked_plots=unlocked_plots,
            composter_started=composter_started,
            anita_fortune_level=anita_fortune_level,
            garden_crop_upgrades=garden_crop_upgrades,
            inventory_api_enabled=inventory_api_enabled,
            items=items,
            pets=pets,
            available_profiles=available_profiles,
        )
        self._cache[cache_key] = (time.monotonic(), profile)
        return profile.model_copy(deep=True)

    def _resolve_uuid(self, cleaned_username: str) -> tuple[str, str]:
        """Look up the Mojang UUID and canonical name; returns (uuid, name)."""
        url = MOJANG_PROFILE_URL.format(username=cleaned_username)
        try:
            response = self._client.get(url)
        except httpx.HTTPError as exc:
            raise HypixelApiError(f"Mojang API request failed: {exc}") from exc
        if response.status_code in (204, 404):
            raise PlayerNotFoundError(
                f"Minecraft player '{cleaned_username}' not found"
            )
        if response.status_code != 200:
            raise HypixelApiError(
                f"Mojang API returned HTTP {response.status_code}"
            )
        try:
            data = response.json()
        except ValueError as exc:
            raise HypixelApiError("Mojang API returned invalid JSON") from exc
        if not isinstance(data, dict) or not data.get("id"):
            raise HypixelApiError("Mojang API response is missing the player id")
        uuid = str(data["id"]).replace("-", "")
        display_username = str(data.get("name") or cleaned_username)
        return uuid, display_username

    def _fetch_profiles(self, uuid: str, display_username: str) -> list[dict]:
        """Fetch the player's SkyBlock profiles, filtered to ones they belong to."""
        try:
            response = self._client.get(
                HYPIXEL_PROFILES_URL,
                params={"uuid": uuid},
                headers={"API-Key": self._api_key},
            )
        except httpx.HTTPError as exc:
            raise HypixelApiError(f"Hypixel profiles request failed: {exc}") from exc
        self._raise_for_hypixel_status(response, "profiles")
        try:
            payload = response.json()
        except ValueError as exc:
            raise HypixelApiError("Hypixel profiles API returned invalid JSON") from exc
        if not isinstance(payload, dict) or payload.get("success") is not True:
            raise HypixelApiError("Hypixel profiles API reported failure")
        profiles = payload.get("profiles")
        if not isinstance(profiles, list):
            profiles = []
        valid_profiles = [
            profile
            for profile in profiles
            if isinstance(profile, dict)
            and isinstance(profile.get("members"), dict)
            and uuid in profile["members"]
        ]
        if not valid_profiles:
            raise HypixelApiError(
                f"No SkyBlock profiles found for '{display_username}'."
            )
        return valid_profiles

    @staticmethod
    def _select_profile(
        profiles: list[dict], profile_id: str | None
    ) -> dict:
        """Pick the target profile per the selection rules in the spec."""
        if profile_id is not None:
            for profile in profiles:
                if profile.get("profile_id") == profile_id:
                    return profile
            raise HypixelApiError(f"Profile '{profile_id}' not found.")

        ironman_selected = [
            profile
            for profile in profiles
            if profile.get("game_mode") == "ironman" and profile.get("selected")
        ]
        if ironman_selected:
            return ironman_selected[0]
        ironman = [
            profile for profile in profiles if profile.get("game_mode") == "ironman"
        ]
        if ironman:
            return ironman[0]
        selected = [profile for profile in profiles if profile.get("selected")]
        if selected:
            return selected[0]
        return profiles[0]

    @staticmethod
    def _parse_pets(member: dict) -> list[OwnedPet]:
        """Build OwnedPet entries, skipping malformed records without a type."""
        pets_raw = (
            (member.get("pets_data") or {}).get("pets") or member.get("pets") or []
        )
        if not isinstance(pets_raw, list):
            return []
        pets: list[OwnedPet] = []
        for entry in pets_raw:
            if not isinstance(entry, dict) or "type" not in entry:
                continue
            try:
                pets.append(
                    OwnedPet(
                        pet_type=str(entry["type"]).upper(),
                        tier=str(entry.get("tier", "COMMON")).upper(),
                        exp=float(entry.get("exp", 0.0)),
                    )
                )
            except (TypeError, ValueError):
                continue
        return pets

    @staticmethod
    def _parse_anita_fortune(member: dict) -> int:
        """Extract Anita's Fortune level from Jacobs Contest perks.

        Reads ``member.jacobs_contest.perks.double_drops``; anything absent,
        non-dict, or not convertible to int degrades to 0.
        """
        jacobs = member.get("jacobs_contest")
        perks = jacobs.get("perks") if isinstance(jacobs, dict) else None
        if not isinstance(perks, dict):
            perks = {}
        try:
            return int(perks.get("double_drops") or 0)
        except (TypeError, ValueError):
            return 0

    def _fetch_garden(
        self, profile_id: str
    ) -> tuple[bool, float, int, int, bool, dict[str, int]]:
        """Fetch Garden state; unavailable gardens degrade to defaults."""
        try:
            response = self._client.get(
                HYPIXEL_GARDEN_URL,
                params={"profile": profile_id},
                headers={"API-Key": self._api_key},
            )
        except httpx.HTTPError as exc:
            raise HypixelApiError(f"Hypixel garden request failed: {exc}") from exc

        if response.status_code == 404:
            return False, 0.0, 0, 0, False, {}
        self._raise_for_hypixel_status(response, "garden")
        try:
            payload = response.json()
        except ValueError as exc:
            raise HypixelApiError("Hypixel garden API returned invalid JSON") from exc

        garden = payload.get("garden") if isinstance(payload, dict) else None
        if not isinstance(garden, dict):
            return False, 0.0, 0, 0, False, {}

        garden_xp = float(garden.get("garden_experience", 0.0) or 0.0)
        garden_level = garden_xp_to_level(garden_xp)
        unlocked_plots = len(garden.get("unlocked_plots_ids") or [])
        composter = garden.get("composter_data") or {}
        upgrades = composter.get("upgrades") or {}
        composter_started = any(
            float(value or 0) > 0 for value in upgrades.values()
        ) or any(
            float(composter.get(key, 0) or 0) > 0
            for key in ("organic_matter", "fuel_units", "compost_units")
        )

        crop_upgrades: dict[str, int] = {}
        upgrades_raw = garden.get("crop_upgrade_levels")
        if isinstance(upgrades_raw, dict):
            for crop_key, tier in upgrades_raw.items():
                try:
                    crop_upgrades[str(crop_key).upper()] = int(tier)
                except (TypeError, ValueError):
                    continue

        return (
            True,
            garden_xp,
            garden_level,
            unlocked_plots,
            composter_started,
            crop_upgrades,
        )

    @staticmethod
    def _raise_for_hypixel_status(response: httpx.Response, endpoint: str) -> None:
        """Map Hypixel API error statuses to HypixelApiError."""
        if response.status_code == 403:
            raise HypixelApiError(_KEY_REJECTED_MESSAGE)
        if response.status_code == 429:
            raise HypixelApiError(_RATE_LIMIT_MESSAGE)
        if response.status_code != 200:
            raise HypixelApiError(
                f"Hypixel {endpoint} API returned HTTP {response.status_code}"
            )
