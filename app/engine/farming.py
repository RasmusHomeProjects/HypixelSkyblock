"""Farming efficiency & progression engine.

Evaluates the curated farming catalog against a player profile and produces
per-item statuses, fortune deltas, effort estimates, an estimated gear
fortune total, ranked next-step recommendations, and per-track views.
"""

from app.models import (
    CatalogItem,
    CropFortune,
    EvaluatedNode,
    FarmingReport,
    GuideData,
    PlayerProfile,
    Prerequisites,
    RecipeSpec,
    Recommendation,
    TrackView,
)

PET_TIER_ORDER = {
    "COMMON": 1,
    "UNCOMMON": 2,
    "RARE": 3,
    "EPIC": 4,
    "LEGENDARY": 5,
    "MYTHIC": 6,
}

GARDEN_CROPS: list[tuple[str, str]] = [
    ("WHEAT", "Wheat"),
    ("CARROT_ITEM", "Carrot"),
    ("POTATO_ITEM", "Potato"),
    ("PUMPKIN", "Pumpkin"),
    ("MELON", "Melon"),
    ("MUSHROOM_COLLECTION", "Mushroom"),
    ("INK_SACK:3", "Cocoa"),
    ("CACTUS", "Cactus"),
    ("SUGAR_CANE", "Sugar Cane"),
    ("NETHER_STALK", "Nether Wart"),
]

# Pixel-art icon slugs under /static/icons/crops/ for each standard crop.
CROP_ICON_SLUGS: dict[str, str] = {
    "WHEAT": "wheat",
    "CARROT_ITEM": "carrot",
    "POTATO_ITEM": "potato",
    "PUMPKIN": "pumpkin",
    "MELON": "melon",
    "MUSHROOM_COLLECTION": "mushroom",
    "INK_SACK:3": "cocoa",
    "CACTUS": "cactus",
    "SUGAR_CANE": "sugar_cane",
    "NETHER_STALK": "nether_wart",
}

TRACK_VIEWS: list[tuple[str, str]] = [
    ("armor", "Armor"),
    ("equipment", "Equipment"),
    ("tools", "Tools & Enchants"),
    ("pets", "Pets"),
    ("milestones", "Garden Milestones"),
]


def _check_prerequisites(profile: PlayerProfile, prereq: Prerequisites) -> str | None:
    """Return the first unmet prerequisite reason, or None when all are met."""
    if (
        prereq.min_skyblock_level > 0
        and profile.skyblock_level < prereq.min_skyblock_level
    ):
        return f"Requires SkyBlock Level {prereq.min_skyblock_level} (currently {profile.skyblock_level})"
    if prereq.garden_unlocked and not profile.garden_unlocked:
        return "Requires unlocking the Garden"
    if prereq.min_farming_level > 0 and profile.farming_level < prereq.min_farming_level:
        return f"Requires Farming {prereq.min_farming_level} (currently {profile.farming_level})"
    if prereq.min_garden_level > 0 and profile.garden_level < prereq.min_garden_level:
        return f"Requires Garden {prereq.min_garden_level} (currently {profile.garden_level})"
    return None


def _is_directly_owned(
    item: CatalogItem,
    profile: PlayerProfile,
    owned_item_ids: set[str],
    owned_enchants: dict[str, int],
    best_pet_tier: dict[str, int],
) -> bool:
    """Direct ownership check for a non-piece_set catalog item."""
    if item.kind == "single_item":
        return any(item_id in owned_item_ids for item_id in item.item_ids)
    if item.kind == "enchant_on_tool":
        return item.enchant_name is not None and owned_enchants.get(
            item.enchant_name.lower(), 0
        ) >= item.min_enchant_level
    if item.kind == "pet":
        return item.pet_type is not None and best_pet_tier.get(
            item.pet_type.upper(), 0
        ) >= PET_TIER_ORDER.get((item.min_pet_tier or "COMMON").upper(), 1)
    if item.kind == "milestone":
        return (
            (not item.require_garden_unlocked or profile.garden_unlocked)
            and profile.unlocked_plots >= item.min_unlocked_plots
            and (not item.require_composter_started or profile.composter_started)
        )
    return False


def _group_slot_ownership(
    group_items: list[CatalogItem], owned_item_ids: set[str]
) -> tuple[dict[str, int], dict[str, float]]:
    """Per-slot highest owned tier order and that tier's per-piece fortune.

    Used for linear ``slot_group`` piece sets (e.g. the farming armor chain).
    A slot counts as owned when any of the item's slot ``item_ids`` or
    ``substitute_item_ids`` is owned; the fortune recorded is the highest
    owned tier's ``stats_fortune`` divided by its piece count.
    """
    highest_tier: dict[str, int] = {}
    slot_fortune: dict[str, float] = {}
    for group_item in group_items:
        piece_count = len(group_item.pieces)
        if piece_count == 0:
            continue
        for piece in group_item.pieces:
            acceptable = set(piece.item_ids) | set(piece.substitute_item_ids)
            if any(item_id in owned_item_ids for item_id in acceptable):
                if group_item.tier_order > highest_tier.get(piece.slot, 0):
                    highest_tier[piece.slot] = group_item.tier_order
                    slot_fortune[piece.slot] = group_item.stats_fortune / piece_count
    return highest_tier, slot_fortune


def _evaluate_linear_piece_set(
    item: CatalogItem,
    group_items: list[CatalogItem],
    profile: PlayerProfile,
    owned_item_ids: set[str],
    has_ranchers: bool,
) -> EvaluatedNode:
    """Evaluate one item of a linear ``slot_group`` piece-set chain."""
    highest_tier, slot_fortune = _group_slot_ownership(group_items, owned_item_ids)
    piece_count = len(item.pieces)
    piece_fortune = item.stats_fortune / piece_count

    actual_owned_count = sum(
        1
        for piece in item.pieces
        if highest_tier.get(piece.slot, 0) >= item.tier_order
    )
    satisfied_slots = {
        piece.slot
        for piece in item.pieces
        if highest_tier.get(piece.slot, 0) >= item.tier_order
    }
    if item.allow_ranchers_boots and has_ranchers:
        satisfied_slots.add("boots")
    missing_slots = [
        piece.slot for piece in item.pieces if piece.slot not in satisfied_slots
    ]

    if not missing_slots:
        return EvaluatedNode(
            item=item,
            status="OWNED",
            owned_pieces=piece_count,
            total_pieces=piece_count,
        )

    remaining_hours = round(
        item.est_effort_hours * (len(missing_slots) / piece_count), 2
    )
    delta_fortune = round(
        sum(
            max(0.0, piece_fortune - slot_fortune.get(slot, 0.0))
            for slot in missing_slots
        ),
        1,
    )
    efficiency = (
        round(delta_fortune / remaining_hours, 1)
        if remaining_hours > 0 and delta_fortune > 0
        else None
    )
    lock_reason = _check_prerequisites(profile, item.prerequisites)
    if lock_reason is not None:
        return EvaluatedNode(
            item=item,
            status="LOCKED",
            owned_pieces=actual_owned_count,
            total_pieces=piece_count,
            delta_fortune=delta_fortune,
            remaining_hours=remaining_hours,
            efficiency_ff_per_hr=efficiency,
            lock_reason=lock_reason,
        )
    status = "PARTIAL" if actual_owned_count > 0 else "NEXT_UP"
    return EvaluatedNode(
        item=item,
        status=status,
        owned_pieces=actual_owned_count,
        total_pieces=piece_count,
        delta_fortune=delta_fortune,
        remaining_hours=remaining_hours,
        efficiency_ff_per_hr=efficiency,
    )


def _evaluate_standalone_piece_set(
    item: CatalogItem,
    profile: PlayerProfile,
    owned_item_ids: set[str],
) -> EvaluatedNode:
    """Evaluate a ``piece_set`` with no ``slot_group`` (e.g. Lotus Equipment)."""
    piece_count = len(item.pieces)
    piece_fortune = item.stats_fortune / piece_count
    satisfied_count = sum(
        1
        for piece in item.pieces
        if any(
            item_id in owned_item_ids
            for item_id in set(piece.item_ids) | set(piece.substitute_item_ids)
        )
    )
    missing_count = piece_count - satisfied_count

    if missing_count == 0:
        return EvaluatedNode(
            item=item,
            status="OWNED",
            owned_pieces=piece_count,
            total_pieces=piece_count,
        )

    remaining_hours = round(item.est_effort_hours * (missing_count / piece_count), 2)
    delta_fortune = round(piece_fortune * missing_count, 1)
    efficiency = (
        round(delta_fortune / remaining_hours, 1)
        if remaining_hours > 0 and delta_fortune > 0
        else None
    )
    lock_reason = _check_prerequisites(profile, item.prerequisites)
    if lock_reason is not None:
        return EvaluatedNode(
            item=item,
            status="LOCKED",
            owned_pieces=satisfied_count,
            total_pieces=piece_count,
            delta_fortune=delta_fortune,
            remaining_hours=remaining_hours,
            efficiency_ff_per_hr=efficiency,
            lock_reason=lock_reason,
        )
    status = "PARTIAL" if satisfied_count > 0 else "NEXT_UP"
    return EvaluatedNode(
        item=item,
        status=status,
        owned_pieces=satisfied_count,
        total_pieces=piece_count,
        delta_fortune=delta_fortune,
        remaining_hours=remaining_hours,
        efficiency_ff_per_hr=efficiency,
    )


def _evaluate_other(
    item: CatalogItem,
    profile: PlayerProfile,
    catalog: list[CatalogItem],
    owned_item_ids: set[str],
    owned_enchants: dict[str, int],
    best_pet_tier: dict[str, int],
) -> EvaluatedNode:
    """Evaluate single_item / enchant_on_tool / pet / milestone catalog items."""
    if _is_directly_owned(item, profile, owned_item_ids, owned_enchants, best_pet_tier):
        return EvaluatedNode(item=item, status="OWNED")

    baseline = 0.0
    if item.slot_group is not None:
        baseline = max(
            (
                other.stats_fortune
                for other in catalog
                if other.kind != "piece_set"
                and other.slot_group == item.slot_group
                and _is_directly_owned(
                    other, profile, owned_item_ids, owned_enchants, best_pet_tier
                )
            ),
            default=0.0,
        )
    if item.replaces_item_id and item.replaces_item_id in owned_item_ids:
        baseline = max(baseline, item.replaces_fortune)

    if (
        item.slot_group is not None
        and not item.is_essential
        and baseline >= item.stats_fortune
    ):
        return EvaluatedNode(item=item, status="SUPERSEDED")

    delta_fortune = round(max(0.0, item.stats_fortune - baseline), 1)
    remaining_hours = round(item.est_effort_hours, 2)
    efficiency = (
        round(delta_fortune / remaining_hours, 1)
        if remaining_hours > 0 and delta_fortune > 0
        else None
    )
    lock_reason = _check_prerequisites(profile, item.prerequisites)
    if lock_reason is not None:
        return EvaluatedNode(
            item=item,
            status="LOCKED",
            delta_fortune=delta_fortune,
            remaining_hours=remaining_hours,
            efficiency_ff_per_hr=efficiency,
            lock_reason=lock_reason,
        )
    return EvaluatedNode(
        item=item,
        status="NEXT_UP",
        delta_fortune=delta_fortune,
        remaining_hours=remaining_hours,
        efficiency_ff_per_hr=efficiency,
    )


def _estimate_gear_fortune(
    profile: PlayerProfile,
    catalog: list[CatalogItem],
    owned_item_ids: set[str],
    owned_enchants: dict[str, int],
    best_pet_tier: dict[str, int],
) -> float:
    """Sum the fortune currently contributed by owned gear (rounded to 1 dp)."""
    total = 0.0

    # Linear piece-set slot groups: per-slot fortune of the highest owned tier.
    slot_groups = {
        item.slot_group
        for item in catalog
        if item.kind == "piece_set" and item.slot_group is not None
    }
    for group in slot_groups:
        group_items = [
            item
            for item in catalog
            if item.kind == "piece_set" and item.slot_group == group
        ]
        _, slot_fortune = _group_slot_ownership(group_items, owned_item_ids)
        total += sum(slot_fortune.values())

    # Items already replaced by an owned upgrade must not double-count.
    replaced_item_ids = {
        item.replaces_item_id
        for item in catalog
        if item.replaces_item_id
        and _is_directly_owned(item, profile, owned_item_ids, owned_enchants, best_pet_tier)
    }

    # Standalone piece sets: one piece fortune per owned, non-replaced piece.
    for item in catalog:
        if item.kind == "piece_set" and item.slot_group is None:
            piece_fortune = item.stats_fortune / len(item.pieces)
            for piece in item.pieces:
                if any(
                    item_id in owned_item_ids and item_id not in replaced_item_ids
                    for item_id in piece.item_ids
                ):
                    total += piece_fortune

    # Directly owned non-piece-set items: flat fortune, or per-group maximum.
    group_max_fortune: dict[str, float] = {}
    for item in catalog:
        if item.kind == "piece_set":
            continue
        if not _is_directly_owned(
            item, profile, owned_item_ids, owned_enchants, best_pet_tier
        ):
            continue
        if item.slot_group is None:
            total += item.stats_fortune
        else:
            group_max_fortune[item.slot_group] = max(
                group_max_fortune.get(item.slot_group, 0.0), item.stats_fortune
            )
    total += sum(group_max_fortune.values())

    return round(total, 1)


def _build_crop_fortunes(
    profile: PlayerProfile, gear_ff: float
) -> list[CropFortune]:
    """Sum global Fortune sources per Garden crop (no extra API data needed).

    Global components: Farming level (+4/level), unlocked plots (+3 each),
    Anita's Fortune (+4/level), and estimated gear fortune. Each crop adds
    +5 FF per Garden crop-upgrade tier. Unknown crop keys with a positive
    tier (e.g. newer Greenhouse crops) are appended sorted by key.
    """
    farming_level_ff = profile.farming_level * 4
    plots_ff = profile.unlocked_plots * 3
    anita_ff = profile.anita_fortune_level * 4
    base_global_ff = farming_level_ff + plots_ff + anita_ff + gear_ff

    def breakdown(tier: int, upgrade_ff: int) -> str:
        return (
            f"Farming +{farming_level_ff} · Plots +{plots_ff} · Anita +{anita_ff}"
            f" · Gear +{gear_ff:g} · Upgrade T{tier} +{upgrade_ff}"
        )

    crops: list[CropFortune] = []
    standard_keys = {crop_key for crop_key, _ in GARDEN_CROPS}
    for crop_key, crop_name in GARDEN_CROPS:
        tier = max(0, int(profile.garden_crop_upgrades.get(crop_key, 0)))
        upgrade_ff = tier * 5
        crops.append(
            CropFortune(
                crop_key=crop_key,
                name=crop_name,
                upgrade_level=tier,
                total_fortune=round(base_global_ff + upgrade_ff),
                breakdown=breakdown(tier, upgrade_ff),
                icon=CROP_ICON_SLUGS.get(crop_key, "default"),
            )
        )
    for crop_key in sorted(profile.garden_crop_upgrades):
        if crop_key in standard_keys:
            continue
        tier = max(0, int(profile.garden_crop_upgrades[crop_key]))
        if tier <= 0:
            continue
        upgrade_ff = tier * 5
        crops.append(
            CropFortune(
                crop_key=crop_key,
                name=" ".join(
                    word.capitalize() for word in crop_key.replace("_", " ").split()
                ),
                upgrade_level=tier,
                total_fortune=round(base_global_ff + upgrade_ff),
                breakdown=breakdown(tier, upgrade_ff),
                icon="default",
            )
        )
    return crops


def _build_recommendations(
    profile: PlayerProfile, nodes: list[EvaluatedNode]
) -> list[Recommendation]:
    """Rank the top 4 next steps, falling back to a level-grind card."""
    eligible = [node for node in nodes if node.status in ("NEXT_UP", "PARTIAL")]
    essentials = sorted(
        [node for node in eligible if node.item.is_essential],
        key=lambda node: (node.remaining_hours, node.item.name),
    )
    fortune_picks = sorted(
        [
            node
            for node in eligible
            if not node.item.is_essential
            and node.delta_fortune > 0
            and node.efficiency_ff_per_hr is not None
        ],
        key=lambda node: (
            -node.efficiency_ff_per_hr,
            node.remaining_hours,
            node.item.name,
        ),
    )
    recommendations = [
        Recommendation(
            id=node.item.id,
            name=node.item.name,
            rarity=node.item.rarity,
            is_essential=node.item.is_essential,
            delta_fortune=node.delta_fortune,
            remaining_hours=node.remaining_hours,
            efficiency_ff_per_hr=node.efficiency_ff_per_hr,
            stats_summary=node.item.stats_summary,
            ironman_how_to=node.item.ironman_how_to,
            progress_label=(
                f"{node.owned_pieces}/{node.total_pieces} pieces"
                if node.status == "PARTIAL"
                else None
            ),
            guide=node.item.guide,
        )
        for node in (essentials + fortune_picks)[:4]
    ]

    if not recommendations:
        locked_farming_nodes = [
            node
            for node in nodes
            if node.status == "LOCKED"
            and node.item.prerequisites.min_farming_level > profile.farming_level
        ]
        if locked_farming_nodes:
            next_gate = min(
                node.item.prerequisites.min_farming_level
                for node in locked_farming_nodes
            )
            unlocked_names = [
                node.item.name
                for node in locked_farming_nodes
                if node.item.prerequisites.min_farming_level == next_gate
            ]
            levels_needed = next_gate - profile.farming_level
            recommendations.append(
                Recommendation(
                    id=f"level_farming_{next_gate}",
                    name=f"Level Farming to {next_gate}",
                    rarity="rare",
                    is_essential=True,
                    delta_fortune=float(levels_needed * 4),
                    remaining_hours=round(max(0.5, levels_needed * 0.75), 1),
                    efficiency_ff_per_hr=None,
                    stats_summary=[
                        "+4 Farming Fortune per level",
                        f"Unlocks: {', '.join(unlocked_names)}",
                    ],
                    ironman_how_to=(
                        "Farm Mushrooms or Pumpkins in the Garden with a Rabbit "
                        "Pet equipped to reach the next Farming level gate quickly."
                    ),
                    guide=GuideData(
                        where=["The Garden"],
                        steps=[
                            "Equip a Rabbit Pet (Uncommon or higher) for bonus Farming XP.",
                            "Farm Mushrooms (with a Fungi Cutter) or Pumpkins in dedicated Garden plots.",
                            "Complete Garden Visitor offers as they arrive for quick bursts of Farming and Garden XP.",
                        ],
                        fastest_method=(
                            "Mushroom farming with a Fungi Cutter and Rabbit Pet gives "
                            "the fastest Farming XP per hour on Ironman."
                        ),
                        recipe=RecipeSpec(
                            kind="milestone",
                            title=f"Target: Farming Level {next_gate}",
                            costs=[
                                f"Reach Farming {next_gate} (currently {profile.farming_level})"
                            ],
                        ),
                    ),
                )
            )
    return recommendations


def evaluate_farming(
    profile: PlayerProfile, catalog: list[CatalogItem]
) -> FarmingReport:
    """Evaluate the farming catalog against a player profile."""
    owned_item_ids = {item.item_id for item in profile.items}

    owned_enchants: dict[str, int] = {}
    for item in profile.items:
        for name, level in item.enchantments.items():
            key = name.lower()
            if level > owned_enchants.get(key, 0):
                owned_enchants[key] = level

    best_pet_tier: dict[str, int] = {}
    for pet in profile.pets:
        key = pet.pet_type.upper()
        rank = PET_TIER_ORDER.get(pet.tier.upper(), 0)
        if rank > best_pet_tier.get(key, 0):
            best_pet_tier[key] = rank

    has_ranchers = "RANCHERS_BOOTS" in owned_item_ids

    nodes: list[EvaluatedNode] = []
    for item in catalog:
        if item.kind == "piece_set":
            if item.slot_group is not None:
                group_items = [
                    other
                    for other in catalog
                    if other.kind == "piece_set" and other.slot_group == item.slot_group
                ]
                nodes.append(
                    _evaluate_linear_piece_set(
                        item, group_items, profile, owned_item_ids, has_ranchers
                    )
                )
            else:
                nodes.append(_evaluate_standalone_piece_set(item, profile, owned_item_ids))
        else:
            nodes.append(
                _evaluate_other(
                    item, profile, catalog, owned_item_ids, owned_enchants, best_pet_tier
                )
            )

    estimated_gear_fortune = _estimate_gear_fortune(
        profile, catalog, owned_item_ids, owned_enchants, best_pet_tier
    )

    crop_fortunes = _build_crop_fortunes(profile, estimated_gear_fortune)

    recommendations = _build_recommendations(profile, nodes)

    nodes_by_track: dict[str, list[EvaluatedNode]] = {
        track_id: [] for track_id, _ in TRACK_VIEWS
    }
    for node in nodes:
        nodes_by_track[node.item.track].append(node)
    tracks = [
        TrackView(
            track_id=track_id,
            title=title,
            nodes=nodes_by_track[track_id],
            total_count=len(nodes_by_track[track_id]),
            owned_count=sum(
                1
                for n in nodes_by_track[track_id]
                if n.status in ("OWNED", "SUPERSEDED")
            ),
        )
        for track_id, title in TRACK_VIEWS
    ]

    return FarmingReport(
        profile=profile,
        estimated_gear_fortune=estimated_gear_fortune,
        recommendations=recommendations,
        tracks=tracks,
        crop_fortunes=crop_fortunes,
    )
