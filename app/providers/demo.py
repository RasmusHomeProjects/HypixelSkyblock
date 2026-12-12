"""Demo profile provider with a static early-game Ironman profile."""

from app.models import OwnedItem, PlayerProfile, ProfileSummary

DEMO_UUID = "00000000000000000000000000000001"


class DemoProfileProvider:
    """Returns a fresh, fixed early-game Ironman profile on every call.

    Implements :class:`app.providers.base.ProfileProvider`. The arguments are
    accepted for interface compatibility but do not change the result.
    """

    def get_profile(
        self,
        username: str = "DemoFarmer",
        profile_id: str | None = None,
        force_refresh: bool = False,
    ) -> PlayerProfile:
        """Return the demo profile, freshly constructed on every call."""
        return PlayerProfile(
            username="DemoFarmer",
            uuid=DEMO_UUID,
            profile_id="demo-ironman-peach",
            cute_name="Peach",
            game_mode="ironman",
            skyblock_level=35,
            farming_xp=1_222_425.0,
            farming_level=22,
            garden_unlocked=True,
            garden_xp=570.0,
            garden_level=4,
            unlocked_plots=3,
            composter_started=True,
            anita_fortune_level=1,
            garden_crop_upgrades={"WHEAT": 2, "CARROT_ITEM": 1, "MELON": 1},
            inventory_api_enabled=True,
            items=[
                OwnedItem(
                    item_id="FARM_ARMOR_HELMET",
                    display_name="Farm Armor Helmet",
                    source="inv_armor",
                ),
                OwnedItem(
                    item_id="FARM_ARMOR_CHESTPLATE",
                    display_name="Farm Armor Chestplate",
                    source="inv_armor",
                ),
                OwnedItem(
                    item_id="FARM_ARMOR_LEGGINGS",
                    display_name="Farm Armor Leggings",
                    source="inv_armor",
                ),
                OwnedItem(
                    item_id="FARM_ARMOR_BOOTS",
                    display_name="Farm Armor Boots",
                    source="inv_armor",
                ),
                OwnedItem(
                    item_id="ADVANCED_GARDENING_HOE",
                    display_name="Advanced Gardening Hoe",
                    enchantments={"harvesting": 5},
                    source="inv_contents",
                ),
            ],
            pets=[],
            available_profiles=[
                ProfileSummary(
                    profile_id="demo-ironman-peach",
                    cute_name="Peach",
                    game_mode="ironman",
                    selected=True,
                )
            ],
        )
