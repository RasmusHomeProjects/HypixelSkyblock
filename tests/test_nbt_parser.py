"""Tests for Task 2: NBT inventory parsing (Base64 + Gzip + NBT)."""

import base64
import gzip
import io

import nbtlib
import pytest

from app.providers.nbt_parser import (
    extract_member_items,
    parse_nbt_inventory,
    strip_mc_formatting,
)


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
    lore: list[str] | None = None,
) -> nbtlib.Compound:
    """Build one inventory slot compound with Hypixel-style ExtraAttributes."""
    extra_attributes: dict[str, object] = {"id": nbtlib.String(item_id)}
    if modifier is not None:
        extra_attributes["modifier"] = nbtlib.String(modifier)
    if enchantments:
        extra_attributes["enchantments"] = nbtlib.Compound(
            {name: nbtlib.Int(level) for name, level in enchantments.items()}
        )
    tag: dict[str, object] = {"ExtraAttributes": nbtlib.Compound(extra_attributes)}
    display: dict[str, object] = {}
    if display_name is not None:
        display["Name"] = nbtlib.String(display_name)
    if lore is not None:
        display["Lore"] = nbtlib.List[nbtlib.String](lore)
    if display:
        tag["display"] = nbtlib.Compound(display)
    return nbtlib.Compound({"tag": nbtlib.Compound(tag)})


def test_strip_mc_formatting_removes_color_codes():
    assert strip_mc_formatting("§aMelon Helmet §6★") == "Melon Helmet ★"


def test_strip_mc_formatting_plain_text_unchanged():
    assert strip_mc_formatting("Melon Helmet") == "Melon Helmet"
    assert strip_mc_formatting("  §bEnraged Melon  ") == "Enraged Melon"


def test_parse_nbt_inventory_extracts_items():
    blob = _encode_nbt_items(
        [
            nbtlib.Compound({}),
            _item_compound(
                "MELON_HELMET",
                display_name="§aMelon Helmet §6★",
                modifier="bustling",
            ),
            _item_compound(
                "ADVANCED_GARDING_HOE",
                enchantments={"Replenish": 1, "harvesting": 5},
            ),
        ]
    )

    items = parse_nbt_inventory(blob, source="inv_contents")

    assert [item.item_id for item in items] == ["MELON_HELMET", "ADVANCED_GARDING_HOE"]
    helmet, hoe = items
    assert helmet.display_name == "Melon Helmet ★"
    assert helmet.enchantments == {}
    assert helmet.reforge == "bustling"
    assert helmet.source == "inv_contents"
    assert hoe.display_name == "ADVANCED_GARDING_HOE"
    assert hoe.enchantments == {"replenish": 1, "harvesting": 5}
    assert hoe.reforge is None
    assert hoe.source == "inv_contents"


@pytest.mark.parametrize(
    "corrupt_blob",
    [
        "not-valid-base64!!!",
        base64.b64encode(b"plain text, not gzip").decode("ascii"),
        "",
    ],
    ids=["bad-base64", "not-gzip", "empty-string"],
)
def test_parse_nbt_inventory_corrupt_data_returns_empty(corrupt_blob):
    assert parse_nbt_inventory(corrupt_blob) == []


def test_extract_member_items_v2_nested_inventory():
    member = {
        "inventory": {
            "inv_contents": {"type": 0, "data": _encode_nbt_items([])},
            "inv_armor": None,
            "equipment_contents": {},
            "wardrobe_contents": {
                "type": 0,
                "data": _encode_nbt_items(
                    [_item_compound("FARM_ARMOR_HELMET", display_name="§dFarm Armor Helmet")]
                ),
            },
            "ender_chest_contents": {"type": 0, "data": ""},
            "backpack_contents": {
                "0": None,
                "1": {},
                "2": {"type": 0, "data": _encode_nbt_items([_item_compound("LOTUS_BELT")])},
            },
        }
    }

    items, inventory_api_enabled = extract_member_items(member)

    assert inventory_api_enabled is True
    by_id = {item.item_id: item for item in items}
    assert set(by_id) == {"FARM_ARMOR_HELMET", "LOTUS_BELT"}
    assert by_id["FARM_ARMOR_HELMET"].source == "wardrobe_contents"
    assert by_id["LOTUS_BELT"].source == "backpack_2"


def test_extract_member_items_legacy_toplevel_fallback():
    member = {
        "inv_contents": {
            "type": 0,
            "data": _encode_nbt_items([_item_compound("ENCHANTED_CARROT")]),
        },
        "inv_armor": {
            "type": 0,
            "data": _encode_nbt_items([_item_compound("FARM_ARMOR_HELMET")]),
        },
    }

    items, inventory_api_enabled = extract_member_items(member)

    assert inventory_api_enabled is True
    assert {item.item_id for item in items} == {"ENCHANTED_CARROT", "FARM_ARMOR_HELMET"}


def test_extract_member_items_mixed_inventory_and_toplevel_containers():
    member = {
        "inventory": {
            "inv_contents": {"type": 0, "data": _encode_nbt_items([_item_compound("MELON")])},
        },
        "inv_armor": {"type": 0, "data": _encode_nbt_items([_item_compound("RANCHERS_BOOTS")])},
    }

    items, inventory_api_enabled = extract_member_items(member)

    assert inventory_api_enabled is True
    assert {item.item_id for item in items} == {"MELON", "RANCHERS_BOOTS"}


def test_extract_member_items_inventory_api_disabled():
    assert extract_member_items({"inventory": {}}) == ([], False)


def test_parse_nbt_inventory_accepts_line_wrapped_base64():
    blob = _encode_nbt_items(
        [
            _item_compound("FARM_ARMOR_HELMET", display_name="Farm Armor Helmet"),
            _item_compound("LOTUS_BELT", enchantments={"harvesting": 2}),
        ]
    )
    wrapped = "\n".join(blob[i : i + 64] for i in range(0, len(blob), 64))
    assert "\n" in wrapped  # sanity: the blob is long enough to be wrapped

    wrapped_items = parse_nbt_inventory(wrapped, source="inv_contents")

    assert wrapped_items == parse_nbt_inventory(blob, source="inv_contents")
    assert [item.item_id for item in wrapped_items] == ["FARM_ARMOR_HELMET", "LOTUS_BELT"]


def test_rarity_defaults_to_common_when_lore_missing():
    blob = _encode_nbt_items([_item_compound("DIAMOND_SWORD", display_name="D-Sword")])
    (item,) = parse_nbt_inventory(blob)
    assert item.rarity == "common"


@pytest.mark.parametrize(
    ("lore_line", "expected"),
    [
        ("§6§lLEGENDARY SWORD", "legendary"),
        ("§a§lUNCOMMON HELMET", "uncommon"),
        ("§d§lMYTHIC HOE", "mythic"),
        ("§5§lDIVINE BLOCK", "mythic"),
        ("§c§lSPECIAL STAFF", "mythic"),
        ("§9§lEPIC CAT", "epic"),
        ("§1§lRARE FISH", "rare"),
    ],
)
def test_rarity_extracted_from_lore_lines(lore_line, expected):
    blob = _encode_nbt_items([_item_compound("AN_ITEM", lore=[lore_line])])
    (item,) = parse_nbt_inventory(blob)
    assert item.rarity == expected


def test_rarity_scans_lore_from_the_end_and_uncommon_beats_common():
    # End-first: the last matching line wins.
    blob = _encode_nbt_items(
        [_item_compound("AN_ITEM", lore=["§a§lUNCOMMON HELMET", "§6§lLEGENDARY SWORD"])]
    )
    (item,) = parse_nbt_inventory(blob)
    assert item.rarity == "legendary"

    # Whole-word matching: UNCOMMON inside a longer word must not match.
    blob2 = _encode_nbt_items([_item_compound("AN_ITEM", lore=["§7§lUNCOMMONER STUFF"])])
    (item2,) = parse_nbt_inventory(blob2)
    assert item2.rarity == "common"

    # Empty lines are skipped, non-list lore degrades to common.
    blob3 = _encode_nbt_items(
        [_item_compound("AN_ITEM", lore=["", "§a§lUNCOMMON GLOVES"])]
    )
    (item3,) = parse_nbt_inventory(blob3)
    assert item3.rarity == "uncommon"


def test_rarity_degrades_to_common_when_lore_is_not_a_list():
    # A String-valued Lore must not raise and must not match rarity tokens.
    compound = nbtlib.Compound(
        {
            "tag": nbtlib.Compound(
                {
                    "ExtraAttributes": nbtlib.Compound({"id": nbtlib.String("AN_ITEM")}),
                    "display": nbtlib.Compound(
                        {"Lore": nbtlib.String("§a§lUNCOMMON HELMET")}
                    ),
                }
            )
        }
    )
    (item,) = parse_nbt_inventory(_encode_nbt_items([compound]))
    assert item.rarity == "common"
