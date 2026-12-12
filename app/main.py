"""FastAPI web application for the SkyBlock Ironman Progression Guide."""

from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from starlette.templating import Jinja2Templates

from app.config import get_settings
from app.engine.catalog import load_farming_catalog
from app.engine.farming import evaluate_farming
from app.models import FarmingReport, OwnedItem
from app.providers.base import (
    ApiKeyMissingError,
    HypixelApiError,
    PlayerNotFoundError,
    ProfileProvider,
)
from app.providers.demo import DemoProfileProvider
from app.providers.hypixel import HypixelAPIProvider

SKILLS: list[tuple[str, str]] = [
    ("farming", "Farming"),
    ("mining", "Mining"),
    ("fishing", "Fishing"),
    ("combat", "Combat"),
    ("foraging", "Foraging"),
    ("enchanting", "Enchanting"),
    ("alchemy", "Alchemy"),
]

_SKILL_TITLES: dict[str, str] = dict(SKILLS)
_PROVIDER_ERRORS = (PlayerNotFoundError, ApiKeyMissingError, HypixelApiError)
_BASE_DIR = Path(__file__).resolve().parent

_CONTAINER_SECTIONS: list[tuple[str, str]] = [
    ("inv_armor", "Equipped Armor"),
    ("equipment_contents", "Equipment"),
    ("inv_contents", "Inventory"),
    ("wardrobe_contents", "Wardrobe"),
    ("ender_chest_contents", "Ender Chest"),
    ("personal_vault_contents", "Personal Vault"),
]

# Icon filenames (from app/static/icons/recipes/) per My Stats container section.
CONTAINER_ICONS: dict[str, str] = {
    "inv_armor": "sprout_armor.png",
    "equipment_contents": "lotus_equipment.png",
    "inv_contents": "barrel.png",
    "wardrobe_contents": "armor_stand.png",
    "ender_chest_contents": "ender_chest.png",
    "personal_vault_contents": "iron_block.png",
    "backpack": "bundle.png",
    "other": "nether_star.png",
}


def _group_items_by_container(items: list[OwnedItem]) -> list[dict]:
    """Group owned items into SkyCrypt-style container sections.

    The six standard containers plus Backpacks are always present (even when
    empty, so an empty container is distinguishable from an unscanned one);
    "Other" is only included when it holds items.
    """
    sections: dict[str, dict] = {
        section_id: {"id": section_id, "title": title, "items": []}
        for section_id, title in _CONTAINER_SECTIONS
    }
    backpacks = {"id": "backpack", "title": "Backpacks", "items": []}
    other = {"id": "other", "title": "Other", "items": []}

    for item in items:
        source = item.source or ""
        if source in sections:
            sections[source]["items"].append(item)
        elif source.startswith("backpack_"):
            backpacks["items"].append(item)
        else:
            other["items"].append(item)

    result = [*sections.values(), backpacks]
    if other["items"]:
        result.append(other)
    return result


def _format_pet_name(pet_type: str) -> str:
    """Format a pet type key for display ('MOOSHROOM_COW' -> 'Mooshroom Cow')."""
    return " ".join(word.capitalize() for word in pet_type.replace("_", " ").split())


ITEM_ICONS: dict[str, str] = {
    "farmhand_armor": "farmhand_armor.png",
    "haymaker_armor": "haymaker_armor.png",
    "sprout_armor": "sprout_armor.png",
    "tater_armor": "tater_armor.png",
    "cropie_armor": "cropie_armor.png",
    "squash_armor": "squash_armor.png",
    "fermento_armor": "fermento_armor.png",
    "helianthus_armor": "helianthus_armor.png",
    "lotus_equipment": "lotus_equipment.png",
    "pest_vest": "pest_vest.png",
    "advanced_gardening_tool": "gardening_hoe.png",
    "replenish_enchant": "enchanted_book.png",
    "ranchers_boots": "ranchers_boots.png",
    "first_crop_tool": "crop_tool.png",
    "rabbit_pet": "rabbit_pet.png",
    "elephant_pet": "elephant_pet.png",
    "mooshroom_cow_pet": "mooshroom_pet.png",
    "unlock_garden": "garden_icon.png",
    "garden_plots_composter": "composter.png",
}

TRACK_ICONS: dict[str, str] = {
    "armor": "sprout_armor.png",
    "equipment": "lotus_equipment.png",
    "tools": "crop_tool.png",
    "pets": "rabbit_pet.png",
    "milestones": "composter.png",
}

SKILL_ICONS: dict[str, str] = {
    "farming": "golden_hoe.png",
    "stats": "nether_star.png",
    "mining": "diamond_pickaxe.png",
    "fishing": "fishing_rod.png",
    "combat": "diamond_sword.png",
    "foraging": "diamond_axe.png",
    "enchanting": "enchanted_book.png",
    "alchemy": "brewing_stand.png",
}


def _item_icon_for(item_id: str) -> str:
    """Resolve a recipe/item icon filename for any catalog or synthetic item id."""
    if item_id in ITEM_ICONS:
        return ITEM_ICONS[item_id]
    if item_id.startswith("level_farming_"):
        return "golden_hoe.png"
    return "wheat.png"


# Pet icon lookup keyed by Hypixel pet type (case-insensitive via .upper()).
# Unknown pet types degrade to the generic egg icon.
_PET_ICONS: dict[str, str] = {
    "RABBIT": "rabbit_pet.png",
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
    "SNAIL": "slime_ball.png",
    "JELLYFISH": "slime_ball.png",
    "SHEEP": "wheat.png",
    "COW": "wheat.png",
    "GOLEM": "iron_block.png",
    "IRON_GOLEM": "iron_block.png",
    "COPPER_GOLEM": "copper_block.png",
    "SNOWMAN": "snowball.png",
    "SKELETON": "bone.png",
    "GRANDMA_WOLF": "bone.png",
    "WITHER_SKELETON": "coal.png",
    "BAL": "magma_cream.png",
    "PHOENIX": "blaze_powder.png",
    "HEDGEHOG": "brown_mushroom.png",
    "OWL": "feather.png",
    "SPIRIT": "ghast_tear.png",
    "GOBLIN": "gold_ingot.png",
    "SCATHA": "diamond_pickaxe.png",
    "SUBZERO_WISP": "ice.png",
}


def _pet_icon_for(pet_type: str) -> str:
    """Resolve an icon filename for a pet type key; egg.png when unknown."""
    return _PET_ICONS.get(pet_type.upper(), "egg.png")


# Crop armor sets: crop prefix + armor slot suffix -> set icon.
# (No melon armor icon exists, so MELON_* pieces fall back to tater armor.)
_CROP_ARMOR_ICONS: dict[str, str] = {
    "PUMPKIN": "sprout_armor.png",
    "TATER": "tater_armor.png",
    "MELON": "tater_armor.png",
    "CROPIE": "cropie_armor.png",
    "SQUASH": "squash_armor.png",
    "FERMENTO": "fermento_armor.png",
    "HELIANTHUS": "helianthus_armor.png",
}

_ARMOR_SLOT_SUFFIXES = ("_HELMET", "_CHESTPLATE", "_LEGGINGS", "_BOOTS")

# Generic armor slot groups: slot token(s) -> icon slot name.
_ARMOR_SLOT_TOKENS: tuple[tuple[frozenset[str], str], ...] = (
    (frozenset({"HELMET", "HAT", "MASK", "HOOD", "CROWN"}), "helmet"),
    (frozenset({"CHESTPLATE", "TUNIC", "JACKET", "VEST"}), "chestplate"),
    (frozenset({"LEGGINGS", "PANTS"}), "leggings"),
    (frozenset({"BOOTS", "SHOES"}), "boots"),
)

# Weapon/tool/accessory token groups for the generic resolver.
_SWORD_TOKENS = frozenset(
    {"SWORD", "BLADE", "KATANA", "DAGGER", "KNIFE", "CLAYMORE", "SCYTHE"}
)
_BOW_TOKENS = frozenset({"BOW", "SHORTBOW"})
_PICKAXE_TOKENS = frozenset({"PICKAXE", "DRILL"})
_AXE_TOKENS = frozenset({"AXE", "TREECAPITATOR", "CHOPPER"})
_SHOVEL_TOKENS = frozenset({"SHOVEL", "SPADE"})
_ACCESSORY_TOKENS = frozenset(
    {"NECKLACE", "CLOAK", "BELT", "GLOVE", "BRACELET", "GAUNTLET"}
)

# Leading variant prefixes stripped before crop/material keyword checks so
# ENCHANTED_WHEAT -> wheat.png, ENCHANTED_HAY_BALE -> hay_bale.png, etc.
_ITEM_VARIANT_PREFIXES = (
    "ENCHANTED_",
    "POLISHED_",
    "CONDENSED_",
    "MUTANT_",
    "TIGHTLY_TIED_",
    "BOX_OF_",
    "PACKED_",
)

# Crop/ore/block/material keywords, checked in order. Specific multi-word
# keys come first so generic keys never shadow them (GOLDEN_CARROT before
# GOLD, BAKED_POTATO before POTATO, WRITABLE_BOOK before BOOK,
# CRYING_OBSIDIAN before OBSIDIAN, ...), and SPIDER before EYE so
# SPIDER_EYE resolves to spider_eye.png, not ender_eye.png.
_ITEM_KEYWORD_ICONS: tuple[tuple[str, str], ...] = (
    # Specific multi-word keys first.
    ("GOLDEN_CARROT", "golden_carrot.png"),
    ("GOLDEN_APPLE", "golden_apple.png"),
    ("BAKED_POTATO", "baked_potato.png"),
    ("WRITABLE_BOOK", "writable_book.png"),
    ("CRYING_OBSIDIAN", "crying_obsidian.png"),
    ("SUGAR_CANE", "sugar_cane.png"),
    ("NETHER_STALK", "nether_wart.png"),
    ("NETHER_WART", "nether_wart.png"),
    ("HAY_BALE", "hay_bale.png"),
    ("HAY_BLOCK", "hay_bale.png"),
    ("INK_SACK:3", "cocoa_beans.png"),
    ("INK_SACK:15", "bone_meal.png"),
    ("BONE_MEAL", "bone_meal.png"),
    ("INK_SACK", "ink_sac.png"),
    ("RAW_FISH:1", "salmon.png"),
    ("RAW_FISH:2", "tropical_fish.png"),
    ("RAW_FISH:3", "pufferfish.png"),
    ("RAW_FISH", "cod.png"),
    ("LAVA_BUCKET", "lava_bucket.png"),
    ("WATER_BUCKET", "water_bucket.png"),
    ("MILK_BUCKET", "milk_bucket.png"),
    ("PUMPKIN_SEEDS", "pumpkin_seeds.png"),
    ("MELON_SEEDS", "melon_seeds.png"),
    ("WHEAT_SEEDS", "wheat_seeds.png"),
    ("SEEDS", "wheat_seeds.png"),
    ("MUSHROOM_STEW", "mushroom_stew.png"),
    ("MUSHROOM_SOUP", "mushroom_stew.png"),
    ("RED_MUSHROOM", "red_mushroom.png"),
    ("BROWN_MUSHROOM", "brown_mushroom.png"),
    ("MUSHROOM", "red_mushroom.png"),
    ("FERMENTED_SPIDER_EYE", "fermented_spider_eye.png"),
    ("GLISTERING_MELON", "glistering_melon_slice.png"),
    ("BLAZE_POWDER", "blaze_powder.png"),
    ("HONEY_BOTTLE", "honey_bottle.png"),
    ("FLINT_AND_STEEL", "flint_and_steel.png"),
    ("REDSTONE_TORCH", "redstone_torch.png"),
    ("ENCHANTING_TABLE", "enchanting_table.png"),
    ("ENCHANTMENT_TABLE", "enchanting_table.png"),
    ("CRAFTING_TABLE", "crafting_table.png"),
    ("WORKBENCH", "crafting_table.png"),
    ("ENDER_CHEST", "ender_chest.png"),
    ("FLOWER_POT", "flower_pot.png"),
    ("ITEM_FRAME", "item_frame.png"),
    ("SOUL_SAND", "soul_sand.png"),
    ("END_STONE", "end_stone.png"),
    ("ENDER_STONE", "end_stone.png"),
    ("GLOWSTONE", "glowstone.png"),
    ("COBBLESTONE", "cobblestone.png"),
    ("NETHER_BRICK", "nether_brick.png"),
    ("CLAY_BALL", "clay_ball.png"),
    ("SNOW_BALL", "snowball.png"),
    ("SNOWBALL", "snowball.png"),
    ("GRASS_BLOCK", "garden_icon.png"),
    ("DIAMOND_BLOCK", "diamond_block.png"),
    ("EMERALD_BLOCK", "emerald_block.png"),
    ("GOLD_BLOCK", "gold_block.png"),
    ("IRON_BLOCK", "iron_block.png"),
    ("COPPER_BLOCK", "copper_block.png"),
    ("REDSTONE_BLOCK", "redstone_block.png"),
    ("LAPIS_BLOCK", "lapis_block.png"),
    ("COAL_BLOCK", "coal_block.png"),
    ("SPRUCE_LOG", "spruce_log.png"),
    ("LOG:1", "spruce_log.png"),
    ("BIRCH_LOG", "birch_log.png"),
    ("LOG:2", "birch_log.png"),
    ("JUNGLE_LOG", "jungle_log.png"),
    ("LOG:3", "jungle_log.png"),
    ("ACACIA_LOG", "acacia_log.png"),
    ("DARK_OAK_LOG", "dark_oak_log.png"),
    ("LOG_2:1", "dark_oak_log.png"),
    ("LOG_2", "acacia_log.png"),
    # Crops & farm products.
    ("WHEAT", "wheat.png"),
    ("CARROT", "carrot.png"),
    ("POTATO", "potato.png"),
    ("PUMPKIN", "pumpkin_block.png"),
    ("MELON", "melon_slice.png"),
    ("COCOA", "cocoa_beans.png"),
    ("CACTUS", "cactus.png"),
    ("BEETROOT", "beetroot.png"),
    ("SWEET_BERRIES", "sweet_berries.png"),
    ("BAMBOO", "bamboo.png"),
    ("KELP", "kelp.png"),
    ("SQUASH", "squash.png"),
    ("CROPIE", "cropie.png"),
    ("FERMENTO", "fermento.png"),
    ("SUNFLOWER", "sunflower.png"),
    ("MYCELIUM", "mycelium.png"),
    ("MYCEL", "mycelium.png"),
    # Ores & minerals.
    ("DIAMOND", "diamond.png"),
    ("EMERALD", "emerald.png"),
    ("GOLD", "gold_ingot.png"),
    ("IRON", "iron_ingot.png"),
    ("COPPER", "copper_ingot.png"),
    ("LAPIS", "lapis_lazuli.png"),
    ("REDSTONE", "redstone.png"),
    ("COAL", "coal.png"),
    ("QUARTZ", "quartz.png"),
    ("AMETHYST", "amethyst_shard.png"),
    ("OBSIDIAN", "obsidian.png"),
    # Terrain, wood & utility blocks.
    ("DIRT", "dirt.png"),
    ("GRASS", "garden_icon.png"),
    ("SAND", "sand.png"),
    ("GRAVEL", "gravel.png"),
    ("STONE", "stone.png"),
    ("NETHERRACK", "netherrack.png"),
    ("ICE", "ice.png"),
    ("SNOW", "snow.png"),
    ("CLAY", "clay.png"),
    ("GLASS", "glass.png"),
    ("SPONGE", "sponge.png"),
    ("WOOL", "white_wool.png"),
    ("PLANKS", "oak_planks.png"),
    ("LOG", "oak_log.png"),
    ("WOOD", "oak_planks.png"),
    ("SAPLING", "oak_sapling.png"),
    ("BOOKSHELF", "bookshelf.png"),
    ("FURNACE", "furnace.png"),
    ("ANVIL", "anvil.png"),
    ("BEACON", "beacon.png"),
    ("HOPPER", "hopper.png"),
    ("CHEST", "barrel.png"),
    ("BRICK", "brick.png"),
    ("CAULDRON", "cauldron.png"),
    ("SIGN", "oak_sign.png"),
    ("LEVER", "lever.png"),
    ("RAIL", "rail.png"),
    # Common drops, food & misc.
    ("BUCKET", "bucket.png"),
    ("PEARL", "ender_pearl.png"),
    ("SPIDER", "spider_eye.png"),
    ("EYE", "ender_eye.png"),
    ("BONE", "bone.png"),
    ("STRING", "string.png"),
    ("FEATHER", "feather.png"),
    ("LEATHER", "leather.png"),
    ("PAPER", "paper.png"),
    ("BOOK", "book.png"),
    ("SLIME", "slime_ball.png"),
    ("HONEY", "honeycomb.png"),
    ("GHAST", "ghast_tear.png"),
    ("MAGMA", "magma_cream.png"),
    ("ROTTEN", "rotten_flesh.png"),
    ("RABBIT", "rabbit.png"),
    ("EGG", "egg.png"),
    ("APPLE", "apple.png"),
    ("BREAD", "bread.png"),
    ("BEEF", "cooked_beef.png"),
    ("PORK", "porkchop.png"),
    ("MUTTON", "mutton.png"),
    ("CAKE", "cake.png"),
    ("BOWL", "bowl.png"),
    ("SUGAR", "sugar.png"),
    ("FLINT", "flint.png"),
    ("GUNPOWDER", "gunpowder.png"),
    ("COMPASS", "compass.png"),
    ("MINECART", "minecart.png"),
    ("BOAT", "oak_boat.png"),
    ("CROSSBOW", "crossbow.png"),
    ("TRIDENT", "trident.png"),
    ("SHULKER", "shulker_shell.png"),
    ("PHANTOM", "phantom_membrane.png"),
    ("TORCH", "torch.png"),
    ("LANTERN", "lantern.png"),
    ("EXPERIENCE", "experience_bottle.png"),
    ("CRAFTING", "crafting_table.png"),
)


def _owned_item_icon_for(item: OwnedItem) -> str:
    """Resolve an icon filename for a scanned owned item.

    Real Hypixel ids vary by variant/tier/naming, so the lookup is
    rule-based: farming sets & tools first, then utility items, generic
    armor, weapons & tools, and crop/material keywords (with variant
    prefixes stripped). Falls back to nether_star.png. Every returned
    filename exists in app/static/icons/recipes/.
    """
    item_id = item.item_id.upper()
    name = item.display_name.lower()
    id_tokens = frozenset(item_id.split("_"))
    # Some tools are only identifiable by their display name.
    name_tokens = frozenset(name.upper().split())

    # 1. Farming sets & tools (prefix / substring rules).
    if item_id.startswith("FARM_SUIT_"):
        return "farmhand_armor.png"
    if item_id.startswith("FARM_ARMOR_"):
        return "haymaker_armor.png"
    if item_id.startswith("LOTUS_"):
        return "lotus_equipment.png"
    if "PEST_VEST" in item_id:
        return "pest_vest.png"
    if "RANCHERS_BOOTS" in item_id:
        return "ranchers_boots.png"
    if "FARMER_BOOTS" in item_id:
        return "farmer_boots.png"
    if "GARDENING_HOE" in item_id or "GARDENING_AXE" in item_id:
        return "gardening_hoe.png"
    if any(
        tool in item_id
        for tool in ("THEORETICAL_HOE", "DICER", "FUNGI_CUTTER", "CACTUS_KNIFE", "COCO_CHOPPER")
    ):
        return "crop_tool.png"
    if "IRON_HOE" in item_id:
        return "gardening_hoe.png"
    if "DIAMOND_HOE" in item_id:
        return "crop_tool.png"
    # Crop armor sets: crop prefix + armor slot suffix (never matches bare
    # crops like PUMPKIN or blocks like PUMPKIN_BLOCK).
    for crop, crop_icon in _CROP_ARMOR_ICONS.items():
        if item_id.startswith(crop + "_") and item_id.endswith(_ARMOR_SLOT_SUFFIXES):
            return crop_icon

    # 2. SkyBlock utility / special items (substring / token rules).
    if "SKYBLOCK_MENU" in item_id:
        return "nether_star.png"
    if "COOKIE" in item_id:
        return "cookie.png"
    if "POTION" in item_id:
        return "potion.png"
    if "GRAPPLING_HOOK" in item_id or "FISHING_ROD" in item_id:
        return "fishing_rod.png"
    if "ASPECT_OF_THE_VOID" in item_id:
        return "diamond_shovel.png"
    if "ASPECT_OF_THE_END" in item_id:
        return "diamond_sword.png"
    if "ENCHANTED_BOOK" in item_id:
        return "enchanted_book.png"
    if "POWER_ORB" in item_id:
        return "ender_eye.png"
    if (
        "BACKPACK" in id_tokens
        or "SACK" in id_tokens  # token match: INK_SACK:3 stays a crop
        or "POUCH" in id_tokens
        or "BASKET_OF_SEEDS" in item_id
    ):
        return "bundle.png"
    if "COMPACTOR" in item_id or "COMPOSTER" in item_id:
        return "composter.png"
    if "_GENERATOR_" in item_id or "MINION" in id_tokens:
        return "armor_stand.png"
    if "ABIPHONE" in item_id or "CLOCK" in id_tokens:
        return "clock.png"
    # Wands/staves/blaze rods before the generic ROD token below, because
    # BLAZE_ROD itself contains the ROD token.
    if (
        "WAND" in id_tokens
        or "STAFF" in id_tokens
        or "SCEPTRE" in id_tokens
        or "BLAZE_ROD" in item_id
    ):
        return "blaze_rod.png"
    if "TALISMAN" in id_tokens or "ARTIFACT" in id_tokens or "RELIC" in id_tokens:
        return "totem_of_undying.png"
    if "RING" in id_tokens:  # token match: ST-STRING never matches
        return "ender_eye.png"
    if "ROD" in id_tokens:
        return "fishing_rod.png"

    # 3. Generic armor pieces: slot token + material -> {mat}_{slot}.png.
    for slot_tokens, slot in _ARMOR_SLOT_TOKENS:
        if slot_tokens & id_tokens:
            return f"{_armor_material(item_id)}_{slot}.png"

    # 4. General weapons & tools (tokens on item_id or display name).
    if _SWORD_TOKENS & id_tokens or _SWORD_TOKENS & name_tokens:
        return f"{_sword_material(item_id)}_sword.png"
    if _BOW_TOKENS & id_tokens or _BOW_TOKENS & name_tokens:
        return "bow.png"
    if "ARROW" in id_tokens or "ARROW" in name_tokens:
        return "arrow.png"
    if _PICKAXE_TOKENS & id_tokens or _PICKAXE_TOKENS & name_tokens:
        return f"{_pickaxe_material(item_id)}_pickaxe.png"
    if "HOE" in id_tokens or "HOE" in name_tokens:
        return _hoe_icon(item_id)
    if _AXE_TOKENS & id_tokens or _AXE_TOKENS & name_tokens:
        return f"{_axe_material(item_id)}_axe.png"
    if _SHOVEL_TOKENS & id_tokens or _SHOVEL_TOKENS & name_tokens:
        if "DIAMOND" in id_tokens or "VOID" in id_tokens:
            return "diamond_shovel.png"
        return "iron_shovel.png"
    if "SHEARS" in id_tokens or "SHEARS" in name_tokens:
        return "shears.png"
    if _ACCESSORY_TOKENS & id_tokens or _ACCESSORY_TOKENS & name_tokens:
        return "leather.png"

    # 5. Crops, ores, blocks & common materials (variant prefixes stripped).
    stripped = _strip_variant_prefixes(item_id)
    for keyword, icon in _ITEM_KEYWORD_ICONS:
        if keyword in stripped:
            return icon

    # 6. Fallback.
    return "nether_star.png"


def _armor_material(item_id: str) -> str:
    """Material token for generic armor; unknown materials fall back to iron."""
    tokens = frozenset(item_id.split("_"))
    if "DIAMOND" in tokens:
        return "diamond"
    if {"GOLD", "GOLDEN"} & tokens:
        return "golden"
    if "NETHERITE" in tokens:
        return "netherite"
    if {"CHAIN", "CHAINMAIL"} & tokens:
        return "chainmail"
    return "iron"


def _sword_material(item_id: str) -> str:
    tokens = frozenset(item_id.split("_"))
    if "DIAMOND" in tokens:
        return "diamond"
    if {"GOLD", "GOLDEN"} & tokens:
        return "golden"
    if "NETHERITE" in tokens:
        return "netherite"
    if "STONE" in tokens:
        return "stone"
    if {"WOOD", "WOODEN"} & tokens:
        return "wooden"
    return "iron"


def _pickaxe_material(item_id: str) -> str:
    tokens = frozenset(item_id.split("_"))
    if "DIAMOND" in tokens:
        return "diamond"
    if {"GOLD", "GOLDEN"} & tokens:
        return "golden"
    if "NETHERITE" in tokens:
        return "netherite"
    if "STONE" in tokens:
        return "stone"
    if {"WOOD", "WOODEN"} & tokens:
        return "wooden"
    if "IRON" in tokens:
        return "iron"
    return "diamond"  # drills, mithril, and other unlisted materials


def _axe_material(item_id: str) -> str:
    tokens = frozenset(item_id.split("_"))
    if "DIAMOND" in tokens:
        return "diamond"
    if {"GOLD", "GOLDEN"} & tokens:
        return "golden"
    if "NETHERITE" in tokens:
        return "netherite"
    if "STONE" in tokens:
        return "stone"
    if {"WOOD", "WOODEN"} & tokens:
        return "wooden"
    if "IRON" in tokens:
        return "iron"
    return "golden"  # treecapitator, jungle, sweet, and other unlisted axes


def _hoe_icon(item_id: str) -> str:
    tokens = frozenset(item_id.split("_"))
    if {"GOLD", "GOLDEN"} & tokens:
        return "golden_hoe.png"
    if "NETHERITE" in tokens:
        return "netherite_hoe.png"
    if "STONE" in tokens:
        return "stone_hoe.png"
    if {"WOOD", "WOODEN"} & tokens:
        return "wooden_hoe.png"
    if "IRON" in tokens:
        return "gardening_hoe.png"
    return "crop_tool.png"  # diamond, rookie, and other unlisted hoes


def _strip_variant_prefixes(item_id: str) -> str:
    """Strip leading variant prefixes so ENCHANTED_WHEAT checks as WHEAT."""
    while True:
        for prefix in _ITEM_VARIANT_PREFIXES:
            if item_id.startswith(prefix) and len(item_id) > len(prefix):
                item_id = item_id[len(prefix) :]
                break
        else:
            return item_id


def _build_guides_payload(report: FarmingReport) -> dict[str, dict]:
    """JSON-serializable guide lookup keyed by item/recommendation id.

    Covers every evaluated catalog node plus any recommendation whose id is
    not already present (e.g. the synthetic level-gate fallback card), so the
    interactive guide drawer can resolve every id a page may surface.
    """
    payload: dict[str, dict] = {}
    for track in report.tracks:
        for node in track.nodes:
            payload[node.item.id] = {
                "id": node.item.id,
                "name": node.item.name,
                "rarity": node.item.rarity,
                "icon": _item_icon_for(node.item.id),
                "status": node.status,
                "is_essential": node.item.is_essential,
                "delta_fortune": node.delta_fortune,
                "remaining_hours": node.remaining_hours,
                "efficiency_ff_per_hr": node.efficiency_ff_per_hr,
                "lock_reason": node.lock_reason,
                "stats_summary": node.item.stats_summary,
                "ironman_how_to": node.item.ironman_how_to,
                "guide": node.item.guide.model_dump() if node.item.guide else None,
            }
    for rec in report.recommendations:
        if rec.id in payload:
            continue
        payload[rec.id] = {
            "id": rec.id,
            "name": rec.name,
            "rarity": rec.rarity,
            "icon": _item_icon_for(rec.id),
            "status": "NEXT_UP",
            "is_essential": rec.is_essential,
            "delta_fortune": rec.delta_fortune,
            "remaining_hours": rec.remaining_hours,
            "efficiency_ff_per_hr": rec.efficiency_ff_per_hr,
            "lock_reason": None,
            "stats_summary": rec.stats_summary,
            "ironman_how_to": rec.ironman_how_to,
            "guide": rec.guide.model_dump() if rec.guide else None,
        }
    return payload


def create_app(
    provider: ProfileProvider | None = None,
    api_key_configured: bool | None = None,
) -> FastAPI:
    """Build the app; ``provider`` may be injected for testing."""
    application = FastAPI(title="SkyBlock Ironman Guide")

    if provider is None:
        settings = get_settings()
        provider = HypixelAPIProvider(
            api_key=settings.hypixel_api_key,
            cache_ttl_seconds=settings.cache_ttl_seconds,
        )
        if api_key_configured is None:
            api_key_configured = bool(settings.hypixel_api_key)
    elif api_key_configured is None:
        api_key_configured = True

    catalog = load_farming_catalog()
    demo_provider = DemoProfileProvider()

    application.mount(
        "/static", StaticFiles(directory=str(_BASE_DIR / "static")), name="static"
    )
    templates = Jinja2Templates(directory=str(_BASE_DIR / "templates"))

    def _demo_report() -> FarmingReport:
        return evaluate_farming(demo_provider.get_profile("DemoFarmer"), catalog)

    def _lookup_report(
        username: str, profile_id: str | None, force_refresh: bool
    ) -> tuple[FarmingReport | None, str | None]:
        """Fetch and evaluate a profile, converting provider errors to messages."""
        try:
            profile = provider.get_profile(
                username, profile_id=profile_id or None, force_refresh=force_refresh
            )
        except _PROVIDER_ERRORS as exc:
            return None, str(exc)
        return evaluate_farming(profile, catalog), None

    def _page_context(
        *,
        report: FarmingReport | None,
        is_demo: bool = False,
        error_message: str | None = None,
        active_tab: str = "farming",
        current_username: str | None = None,
    ) -> dict:
        return {
            "skills": SKILLS,
            "active_tab": active_tab,
            "is_demo": is_demo,
            "report": report,
            "error_message": error_message,
            "show_api_key_notice": not api_key_configured,
            "current_username": current_username,
            "item_containers": (
                _group_items_by_container(report.profile.items) if report else []
            ),
            "container_icons": CONTAINER_ICONS,
            "format_pet_name": _format_pet_name,
            "pet_icon_for": _pet_icon_for,
            "owned_item_icon_for": _owned_item_icon_for,
            "item_icon_for": _item_icon_for,
            "track_icons": TRACK_ICONS,
            "skill_icons": SKILL_ICONS,
            "guides_payload": _build_guides_payload(report) if report else {},
            "overall_owned": sum(t.owned_count for t in report.tracks) if report else 0,
            "overall_total": sum(t.total_count for t in report.tracks) if report else 0,
        }

    @application.get("/", response_class=HTMLResponse)
    async def home(
        request: Request,
        demo: int = 0,
        username: str | None = None,
        profile_id: str | None = None,
        refresh: int = 0,
        tab: str = "farming",
    ) -> HTMLResponse:
        if demo == 1:
            return templates.TemplateResponse(
                request,
                "index.html",
                _page_context(report=_demo_report(), is_demo=True, active_tab=tab),
            )
        if username:
            report, error_message = _lookup_report(username, profile_id, bool(refresh))
            return templates.TemplateResponse(
                request,
                "index.html",
                _page_context(
                    report=report,
                    error_message=error_message,
                    active_tab=tab,
                    current_username=username,
                ),
            )
        return templates.TemplateResponse(
            request, "index.html", _page_context(report=None, active_tab=tab)
        )

    @application.get("/demo", response_class=HTMLResponse)
    async def demo_route(request: Request) -> HTMLResponse:
        return templates.TemplateResponse(
            request, "index.html", _page_context(report=_demo_report(), is_demo=True)
        )

    @application.get("/lookup", response_class=HTMLResponse)
    async def lookup(
        request: Request,
        username: str = "",
        profile_id: str | None = None,
        refresh: int = 0,
        tab: str = "farming",
    ) -> HTMLResponse:
        report, error_message = _lookup_report(username, profile_id, bool(refresh))
        return templates.TemplateResponse(
            request,
            "index.html",
            _page_context(
                report=report,
                error_message=error_message,
                active_tab=tab,
                current_username=username or None,
            ),
        )

    @application.get("/tabs/{skill}", response_class=HTMLResponse)
    async def skill_tab(
        request: Request,
        skill: str,
        demo: int = 0,
        username: str | None = None,
        profile_id: str | None = None,
    ) -> HTMLResponse:
        skill_id = skill.lower()
        if skill_id in ("farming", "stats"):
            report: FarmingReport | None = None
            error_message: str | None = None
            is_demo = demo == 1
            if is_demo:
                report = _demo_report()
            elif username:
                report, error_message = _lookup_report(
                    username, profile_id, force_refresh=False
                )
            template = (
                "partials/farming_tab.html"
                if skill_id == "farming"
                else "partials/stats_tab.html"
            )
            return templates.TemplateResponse(
                request,
                template,
                _page_context(
                    report=report,
                    is_demo=is_demo,
                    error_message=error_message,
                    current_username=username,
                ),
            )
        if skill_id not in _SKILL_TITLES:
            raise HTTPException(status_code=404, detail="Unknown skill")
        return templates.TemplateResponse(
            request,
            "partials/placeholder_tab.html",
            {"skill_title": _SKILL_TITLES[skill_id]},
        )

    @application.get("/api/demo")
    async def api_demo() -> FarmingReport:
        return _demo_report()

    @application.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return application


app = create_app()
