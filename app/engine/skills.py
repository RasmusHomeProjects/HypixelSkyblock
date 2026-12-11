"""Skill XP curves for Hypixel SkyBlock Farming and the Garden."""

# XP needed to advance from level N-1 to level N, for levels 1 through 60.
# Cumulative checkpoints: L25=3,022,425 L30=8,022,425 L35=15,522,425
# L40=25,522,425 L45=38,072,425 L50=55,172,425 L55=79,672,425 L60=111,672,425.
FARMING_XP_PER_LEVEL: tuple[int, ...] = (
    50,
    125,
    200,
    300,
    500,
    750,
    1000,
    1500,
    2000,
    3500,
    5000,
    7500,
    10000,
    15000,
    20000,
    30000,
    50000,
    75000,
    100000,
    200000,
    300000,
    400000,
    500000,
    600000,
    700000,
    800000,
    900000,
    1000000,
    1100000,
    1200000,
    1300000,
    1400000,
    1500000,
    1600000,
    1700000,
    1800000,
    1900000,
    2000000,
    2100000,
    2200000,
    2300000,
    2400000,
    2500000,
    2600000,
    2750000,
    2900000,
    3100000,
    3400000,
    3700000,
    4000000,
    4300000,
    4600000,
    4900000,
    5200000,
    5500000,
    5800000,
    6100000,
    6400000,
    6700000,
    7000000,
)

# Cumulative XP required to reach Garden levels 0 through 15.
GARDEN_XP_THRESHOLDS: tuple[int, ...] = (
    0,
    70,
    170,
    320,
    570,
    1070,
    2070,
    3570,
    6070,
    10070,
    20070,
    30070,
    40070,
    50070,
    60070,
    70070,
)

MAX_FARMING_LEVEL = len(FARMING_XP_PER_LEVEL)
MAX_GARDEN_LEVEL = len(GARDEN_XP_THRESHOLDS) - 1


def farming_xp_to_level(xp: float) -> int:
    """Return the Farming level for a total XP amount.

    Negative XP is clamped to 0; the result is capped at level 60.
    """
    if xp < 0:
        xp = 0.0
    level = 0
    cumulative = 0
    for increment in FARMING_XP_PER_LEVEL:
        if cumulative + increment > xp:
            break
        cumulative += increment
        level += 1
    return level


def garden_xp_to_level(xp: float) -> int:
    """Return the Garden level for a total XP amount.

    Negative XP is clamped to 0; the result is capped at level 15.
    """
    if xp < 0:
        xp = 0.0
    level = 0
    for index, threshold in enumerate(GARDEN_XP_THRESHOLDS):
        if threshold <= xp:
            level = index
        else:
            break
    return level
