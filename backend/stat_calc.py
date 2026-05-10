"""
Reverse-engineers the IV+EV combination needed to reproduce observed in-game stats.

The Gen 4 stat formula is:
  HP:    floor((2*B + x) * L/100) + L + 10
  Other: floor((floor((2*B + x) * L/100) + 5) * N)

where x = IV + floor(EV/4), B = base stat, L = level, N = nature modifier (0.9/1.0/1.1).

Given an observed stat we solve for x, then split into IVs and EVs such that
IVs <= 31 and EVs are a multiple of 4. Showdown computes the same final stat.
"""

from __future__ import annotations

NATURE_MODIFIERS: dict[str, dict[str, float]] = {
    "Hardy":    {},
    "Docile":   {},
    "Serious":  {},
    "Bashful":  {},
    "Quirky":   {},
    "Lonely":   {"atk": 1.1, "def": 0.9},
    "Brave":    {"atk": 1.1, "spe": 0.9},
    "Adamant":  {"atk": 1.1, "spa": 0.9},
    "Naughty":  {"atk": 1.1, "spd": 0.9},
    "Bold":     {"def": 1.1, "atk": 0.9},
    "Relaxed":  {"def": 1.1, "spe": 0.9},
    "Impish":   {"def": 1.1, "spa": 0.9},
    "Lax":      {"def": 1.1, "spd": 0.9},
    "Timid":    {"spe": 1.1, "atk": 0.9},
    "Hasty":    {"spe": 1.1, "def": 0.9},
    "Jolly":    {"spe": 1.1, "spa": 0.9},
    "Naive":    {"spe": 1.1, "spd": 0.9},
    "Modest":   {"spa": 1.1, "atk": 0.9},
    "Mild":     {"spa": 1.1, "def": 0.9},
    "Quiet":    {"spa": 1.1, "spe": 0.9},
    "Rash":     {"spa": 1.1, "spd": 0.9},
    "Calm":     {"spd": 1.1, "atk": 0.9},
    "Gentle":   {"spd": 1.1, "def": 0.9},
    "Sassy":    {"spd": 1.1, "spe": 0.9},
    "Careful":  {"spd": 1.1, "spa": 0.9},
}

BASE_STATS: dict[str, dict[str, int]] = {
    "Garchomp":  {"hp": 108, "atk": 130, "def": 95,  "spa": 80,  "spd": 85,  "spe": 102},
    "Infernape": {"hp": 76,  "atk": 104, "def": 71,  "spa": 104, "spd": 71,  "spe": 108},
    "Gyarados":  {"hp": 95,  "atk": 125, "def": 79,  "spa": 60,  "spd": 100, "spe": 81},
    "Gardevoir": {"hp": 68,  "atk": 65,  "def": 65,  "spa": 125, "spd": 115, "spe": 80},
    "Haunter":   {"hp": 45,  "atk": 50,  "def": 45,  "spa": 115, "spd": 55,  "spe": 95},
    "Roserade":  {"hp": 60,  "atk": 70,  "def": 65,  "spa": 125, "spd": 105, "spe": 90},
}


def _calc_stat(base: int, x: int, level: int, nature_mod: float, is_hp: bool) -> int:
    inner = (2 * base + x) * level // 100
    if is_hp:
        return inner + level + 10
    return int((inner + 5) * nature_mod)


def _solve_x(actual: int, base: int, level: int, nature_mod: float, is_hp: bool) -> int:
    """Return x = IV + floor(EV/4) that reproduces `actual`."""
    for x in range(95):  # 0..94 (IV 0-31, EV floor 0-63)
        if _calc_stat(base, x, level, nature_mod, is_hp) == actual:
            return x
    raise ValueError(
        f"No valid x for stat={actual} base={base} level={level} "
        f"nature_mod={nature_mod} is_hp={is_hp}"
    )


def _split_x(x: int) -> tuple[int, int]:
    """Split x = IV + floor(EV/4) into (iv, ev) with iv <= 31."""
    iv = min(x, 31)
    ev = (x - iv) * 4
    return iv, ev


def reverse_engineer(
    species: str,
    level: int,
    nature: str,
    observed: dict[str, int],
) -> tuple[dict[str, int], dict[str, int]]:
    """
    Given observed in-game stats, return (ivs, evs) dicts that reproduce
    those stats exactly in Showdown's stat formula.

    `observed` keys: hp, atk, def, spa, spd, spe
    """
    base = BASE_STATS[species]
    mods = NATURE_MODIFIERS.get(nature, {})

    ivs: dict[str, int] = {}
    evs: dict[str, int] = {}

    for stat, actual in observed.items():
        nat_mod = mods.get(stat, 1.0)
        x = _solve_x(actual, base[stat], level, nat_mod, is_hp=(stat == "hp"))
        iv, ev = _split_x(x)
        ivs[stat] = iv
        evs[stat] = ev

    return ivs, evs
