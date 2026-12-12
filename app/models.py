"""Pydantic domain models for player profiles, catalog items, and reports."""

from typing import Literal

from pydantic import BaseModel, Field, field_validator


class OwnedItem(BaseModel):
    """An item stack owned by the player, as parsed from their profile."""

    item_id: str
    display_name: str
    enchantments: dict[str, int] = Field(default_factory=dict)
    reforge: str | None = None
    rarity: str = "common"
    source: str = ""


class OwnedPet(BaseModel):
    """A pet owned by the player."""

    pet_type: str
    tier: str
    exp: float = 0.0


class ProfileSummary(BaseModel):
    """Summary of one Hypixel SkyBlock profile."""

    profile_id: str
    cute_name: str
    game_mode: str = "normal"
    selected: bool = False


class PlayerProfile(BaseModel):
    """The state of one player profile relevant to the progression guide."""

    username: str
    uuid: str
    profile_id: str
    cute_name: str
    game_mode: str = "normal"
    skyblock_level: int = 0
    farming_xp: float = 0.0
    farming_level: int = 0
    garden_unlocked: bool = False
    garden_xp: float = 0.0
    garden_level: int = 0
    unlocked_plots: int = 0
    composter_started: bool = False
    anita_fortune_level: int = 0
    garden_crop_upgrades: dict[str, int] = Field(default_factory=dict)
    inventory_api_enabled: bool = True
    items: list[OwnedItem] = Field(default_factory=list)
    pets: list[OwnedPet] = Field(default_factory=list)
    available_profiles: list[ProfileSummary] = Field(default_factory=list)


class PieceSpec(BaseModel):
    """One armor/piece slot within a catalog piece set, with acceptable items."""

    slot: str
    item_ids: list[str]
    substitute_item_ids: list[str] = Field(default_factory=list)


class Prerequisites(BaseModel):
    """Progression gates that must be met before a catalog item is reachable."""

    min_farming_level: int = 0
    min_garden_level: int = 0
    min_skyblock_level: int = 0
    garden_unlocked: bool = False


class RecipeSpec(BaseModel):
    """How an item is obtained on Ironman: crafting, shop, upgrade, or milestone."""

    kind: Literal["crafting_grid", "shop", "upgrade", "milestone"]
    title: str
    grid: list[str] = Field(default_factory=list)
    output: str | None = None
    costs: list[str] = Field(default_factory=list)

    @field_validator("grid")
    @classmethod
    def _grid_must_be_empty_or_nine(cls, value: list[str]) -> list[str]:
        if value and len(value) != 9:
            raise ValueError("grid must be empty or exactly 9 slots for a 3x3 layout")
        return value


class GuideData(BaseModel):
    """Curated step-by-step guide content attached to a catalog item or card."""

    where: list[str] = Field(default_factory=list)
    steps: list[str] = Field(default_factory=list)
    fastest_method: str = ""
    recipe: RecipeSpec | None = None


class CatalogItem(BaseModel):
    """One recommended item/step in the progression catalog."""

    id: str
    name: str
    track: Literal["armor", "equipment", "tools", "pets", "milestones"]
    slot_group: str | None = None
    tier_order: int = 0
    rarity: Literal["common", "uncommon", "rare", "epic", "legendary", "mythic"]
    kind: Literal["piece_set", "single_item", "enchant_on_tool", "pet", "milestone"]
    pieces: list[PieceSpec] = Field(default_factory=list)
    item_ids: list[str] = Field(default_factory=list)
    allow_ranchers_boots: bool = False
    enchant_name: str | None = None
    min_enchant_level: int = 1
    pet_type: str | None = None
    min_pet_tier: str | None = None
    require_garden_unlocked: bool = False
    min_unlocked_plots: int = 0
    require_composter_started: bool = False
    replaces_item_id: str | None = None
    replaces_fortune: float = 0.0
    stats_fortune: float = 0.0
    stats_summary: list[str]
    est_effort_hours: float
    is_essential: bool = False
    prerequisites: Prerequisites = Field(default_factory=Prerequisites)
    ironman_how_to: str
    guide: GuideData | None = None


ItemStatus = Literal["OWNED", "PARTIAL", "NEXT_UP", "LOCKED", "SUPERSEDED"]


class EvaluatedNode(BaseModel):
    """A catalog item evaluated against the player's current profile."""

    item: CatalogItem
    status: ItemStatus
    owned_pieces: int = 0
    total_pieces: int = 0
    delta_fortune: float = 0.0
    remaining_hours: float = 0.0
    efficiency_ff_per_hr: float | None = None
    lock_reason: str | None = None


class Recommendation(BaseModel):
    """A recommended next step surfaced to the user."""

    id: str
    name: str
    rarity: str
    is_essential: bool
    delta_fortune: float
    remaining_hours: float
    efficiency_ff_per_hr: float | None
    stats_summary: list[str]
    ironman_how_to: str
    progress_label: str | None = None
    guide: GuideData | None = None


class TrackView(BaseModel):
    """One skill track rendered as a list of evaluated nodes."""

    track_id: str
    title: str
    nodes: list[EvaluatedNode]
    owned_count: int = 0
    total_count: int = 0


class CropFortune(BaseModel):
    """Summed estimated Farming Fortune for one Garden crop."""

    crop_key: str
    name: str
    upgrade_level: int = 0
    total_fortune: int
    breakdown: str
    icon: str = "default"


class FarmingReport(BaseModel):
    """The full report rendered for the farming tab."""

    profile: PlayerProfile
    estimated_gear_fortune: float
    recommendations: list[Recommendation]
    tracks: list[TrackView]
    crop_fortunes: list[CropFortune] = Field(default_factory=list)
