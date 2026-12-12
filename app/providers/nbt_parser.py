"""Parse Hypixel SkyBlock Base64+Gzip+NBT inventory blobs into OwnedItem models."""

import base64
import gzip
import io
import re

import nbtlib

from app.models import OwnedItem

# Minecraft color/style codes: a section sign followed by any single character.
_MC_FORMATTING = re.compile(r"§.", re.DOTALL)

STANDARD_CONTAINERS: tuple[str, ...] = (
    "inv_contents",
    "inv_armor",
    "equipment_contents",
    "wardrobe_contents",
    "ender_chest_contents",
    "personal_vault_contents",
)


def strip_mc_formatting(text: str) -> str:
    """Remove Minecraft § color/style codes and surrounding whitespace."""
    return _MC_FORMATTING.sub("", text).strip()


# Ordered from most to least specific so a longer rarity word wins:
# e.g. "UNCOMMON" must match before "COMMON" inside the same line.
_RARITY_TOKENS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("mythic", re.compile(r"\b(?:MYTHIC|DIVINE|SPECIAL|VERY SPECIAL)\b")),
    ("legendary", re.compile(r"\bLEGENDARY\b")),
    ("epic", re.compile(r"\bEPIC\b")),
    ("rare", re.compile(r"\bRARE\b")),
    ("uncommon", re.compile(r"\bUNCOMMON\b")),
    ("common", re.compile(r"\bCOMMON\b")),
)


def _extract_rarity_from_lore(display: nbtlib.Compound) -> str:
    """Extract a rarity token from an item's display Lore.

    Returns "common" when Lore is missing, not a list, or carries no rarity
    token. Scans Lore lines from the END backwards (Hypixel puts the rarity
    line near the bottom) and matches whole words after stripping § codes
    and upper-casing.
    """
    lore = display.get("Lore")
    if not isinstance(lore, list):
        return "common"
    lines = [strip_mc_formatting(str(line)).upper() for line in lore]
    for line in reversed(lines):
        for rarity, pattern in _RARITY_TOKENS:
            if pattern.search(line):
                return rarity
    return "common"


def parse_nbt_inventory(b64_data: str, source: str = "") -> list[OwnedItem]:
    """Decode a Base64+Gzip+NBT inventory blob into OwnedItem instances.

    Reads the root ``"i"`` slot list and keeps every slot carrying
    ``tag.ExtraAttributes.id``. Corrupt Base64, invalid Gzip, invalid NBT,
    and empty input all yield an empty list instead of raising.
    """
    try:
        cleaned = "".join(b64_data.split())
        raw = gzip.decompress(base64.b64decode(cleaned, validate=True))
        nbt_file = nbtlib.File.parse(io.BytesIO(raw))
    except Exception:
        return []

    slots = nbt_file.get("i")
    if not isinstance(slots, list):
        return []

    items: list[OwnedItem] = []
    for slot in slots:
        item = _parse_slot(slot, source)
        if item is not None:
            items.append(item)
    return items


def _parse_slot(slot: object, source: str) -> OwnedItem | None:
    """Build an OwnedItem from one inventory slot compound.

    Returns None for empty slots or slots missing the expected
    ``tag``/``ExtraAttributes``/``id`` structure.
    """
    if not isinstance(slot, nbtlib.Compound):
        return None
    tag = slot.get("tag")
    if not isinstance(tag, nbtlib.Compound):
        return None
    extra = tag.get("ExtraAttributes")
    if not isinstance(extra, nbtlib.Compound):
        return None
    raw_id = extra.get("id")
    if raw_id is None:
        return None
    item_id = str(raw_id)

    display_name = item_id
    rarity = "common"
    display = tag.get("display")
    if isinstance(display, nbtlib.Compound):
        raw_name = display.get("Name")
        if raw_name is not None:
            display_name = strip_mc_formatting(str(raw_name))
        rarity = _extract_rarity_from_lore(display)

    enchantments: dict[str, int] = {}
    raw_enchantments = extra.get("enchantments")
    if isinstance(raw_enchantments, nbtlib.Compound):
        for key, value in raw_enchantments.items():
            try:
                enchantments[str(key).lower()] = int(value)
            except (TypeError, ValueError):
                continue

    raw_modifier = extra.get("modifier")

    return OwnedItem(
        item_id=item_id,
        display_name=display_name,
        enchantments=enchantments,
        reforge=str(raw_modifier) if raw_modifier is not None else None,
        rarity=rarity,
        source=source,
    )


def extract_member_items(member_data: dict) -> tuple[list[OwnedItem], bool]:
    """Extract owned items from a Hypixel member payload.

    Standard containers are resolved from ``member_data["inventory"]``
    first, falling back to top-level ``member_data`` keys when a container
    key is absent from the inventory dict. Backpack slots are scanned per
    slot key. Returns ``(items, inventory_api_enabled)`` where the flag is
    True only when the resolved ``inv_contents`` container carries
    non-empty Base64 data.
    """
    inventory = member_data.get("inventory")
    if not isinstance(inventory, dict):
        inventory = {}

    items: list[OwnedItem] = []
    for container_name in STANDARD_CONTAINERS:
        container = _resolve_container(inventory, member_data, container_name)
        items.extend(_items_from_container(container, source=container_name))

    backpack = _resolve_container(inventory, member_data, "backpack_contents")
    if isinstance(backpack, dict):
        for slot_key, entry in backpack.items():
            items.extend(_items_from_container(entry, source=f"backpack_{slot_key}"))

    inv_contents = _resolve_container(inventory, member_data, "inv_contents")
    inventory_api_enabled = _container_data(inv_contents) is not None
    return items, inventory_api_enabled


def _resolve_container(inventory: dict, member_data: dict, name: str) -> object:
    """Return the container from the inventory dict, else from top level."""
    if name in inventory:
        return inventory[name]
    return member_data.get(name)


def _container_data(container: object) -> str | None:
    """Return a container's non-empty ``"data"`` string, else None."""
    if isinstance(container, dict):
        data = container.get("data")
        if isinstance(data, str) and data:
            return data
    return None


def _items_from_container(container: object, source: str) -> list[OwnedItem]:
    """Parse a container's Base64 data when present; skip None/empty safely."""
    data = _container_data(container)
    if data is not None:
        return parse_nbt_inventory(data, source=source)
    return []
