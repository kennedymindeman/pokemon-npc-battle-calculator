"""
Converts NPC trainer JSON and user team dicts into Showdown export format strings.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


_NPC_DATA_DIR = Path(__file__).parent / "npc_data"

_NATURE_MODIFIERS = {
    "Hardy", "Docile", "Serious", "Bashful", "Quirky",  # neutral
    "Lonely", "Brave", "Adamant", "Naughty",             # +Atk
    "Bold", "Relaxed", "Impish", "Lax",                  # +Def
    "Timid", "Hasty", "Jolly", "Naive",                  # +Spe
    "Modest", "Mild", "Quiet", "Rash",                   # +SpA
    "Calm", "Gentle", "Sassy", "Careful",                # +SpD
}


def _pokemon_to_showdown(mon: dict[str, Any]) -> str:
    lines: list[str] = []

    species: str = mon["species"]
    item: str | None = mon.get("item")
    header = f"{species} @ {item}" if item else species
    lines.append(header)

    ability: str | None = mon.get("ability")
    if ability:
        lines.append(f"Ability: {ability}")

    level: int = mon.get("level", 50)
    lines.append(f"Level: {level}")

    nature: str | None = mon.get("nature")
    if nature:
        lines.append(f"{nature} Nature")

    evs: dict[str, int] = mon.get("evs", {})
    if evs and any(v > 0 for v in evs.values()):
        ev_str = " / ".join(
            f"{v} {s.upper()}"
            for s, v in evs.items()
            if v > 0
        )
        lines.append(f"EVs: {ev_str}")

    ivs: dict[str, int] = mon.get("ivs", {})
    if ivs and any(v != 31 for v in ivs.values()):
        iv_str = " / ".join(
            f"{v} {s.upper()}"
            for s, v in ivs.items()
            if v != 31
        )
        lines.append(f"IVs: {iv_str}")

    for move in mon.get("moves", []):
        lines.append(f"- {move}")

    return "\n".join(lines)


def team_to_showdown(team: list[dict[str, Any]]) -> str:
    return "\n\n".join(_pokemon_to_showdown(mon) for mon in team)


def load_trainer(game: str, name: str) -> dict[str, Any]:
    """Return a trainer dict from the NPC data files by game and name."""
    gen_map = {"brilliant_diamond": "gen4", "shining_pearl": "gen4"}
    gen_dir = gen_map.get(game, game)
    path = _NPC_DATA_DIR / gen_dir / f"{game}.json"
    data: dict[str, Any] = json.loads(path.read_text())
    for trainer in data["trainers"]:
        if trainer["name"].lower() == name.lower():
            return trainer  # type: ignore[return-value]
    raise ValueError(f"Trainer '{name}' not found in {path}")


def trainer_showdown_team(game: str, name: str) -> str:
    trainer = load_trainer(game, name)
    return team_to_showdown(trainer["team"])
