"""Base protocol and error types for profile providers."""

from typing import Protocol

from app.models import PlayerProfile


class ProfileProviderError(Exception):
    """Base class for all profile provider errors."""


class PlayerNotFoundError(ProfileProviderError):
    """Raised when a Minecraft player or the requested profile cannot be found."""


class ApiKeyMissingError(ProfileProviderError):
    """Raised when the Hypixel API key is not configured."""


class HypixelApiError(ProfileProviderError):
    """Raised when the Hypixel API returns an error or an unexpected payload."""


class ProfileProvider(Protocol):
    """Protocol for providers that resolve a PlayerProfile by username."""

    def get_profile(
        self,
        username: str,
        profile_id: str | None = None,
        force_refresh: bool = False,
    ) -> PlayerProfile: ...
