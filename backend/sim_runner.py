"""
Monte Carlo simulation runner and level finder.

Assumes a local Showdown server is already running on port 8000:
    node backend/showdown/pokemon-showdown start --no-security
"""

from __future__ import annotations

import math
import uuid
from dataclasses import dataclass
from typing import Any, cast

from poke_env import AccountConfiguration, LocalhostServerConfiguration
from poke_env.data import GenData

from backend.npc_bot import NpcBot
from backend.player_bot import PlayerBot, Strategy
from backend.team_builder import team_to_showdown, trainer_showdown_team

# BDSP trainers use several moves introduced in Gen 5+ (Bulldoze, Work Up,
# Dazzling Gleam, etc.) that gen4customgame doesn't know. gen8customgame has
# all moves; the mechanical differences from Gen 4 are negligible for
# early-game in-game battles (no Fairy type, same phys/spec split, same type
# chart for Sinnoh Pokemon).
_BATTLE_FORMAT = "gen8customgame"
_BATCH_SIZE = 100
_EARLY_STOP_CI_WIDTH = 0.05


# ---------------------------------------------------------------------------
# Result types
# ---------------------------------------------------------------------------


@dataclass
class SimulationResult:
    win_rate: float
    confidence_interval_95: tuple[float, float]
    total_simulations: int
    avg_remaining_pokemon: float
    avg_remaining_hp_pct: float


@dataclass
class LevelResult:
    level: int
    species: str
    moves: list[str]
    win_rate: float
    confidence_interval_95: tuple[float, float]
    total_simulations: int


# ---------------------------------------------------------------------------
# Statistics
# ---------------------------------------------------------------------------


def _wilson_ci(wins: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Wilson score 95% CI for a binomial proportion."""
    if n == 0:
        return (0.0, 1.0)
    p = wins / n
    denom = 1 + z**2 / n
    center = (p + z**2 / (2 * n)) / denom
    spread = z * math.sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / denom
    return (max(0.0, center - spread), min(1.0, center + spread))


# ---------------------------------------------------------------------------
# Pokemon data helpers
# ---------------------------------------------------------------------------


def resolve_evolution(species: str, level: int, gen: int = 4) -> str:
    """Return the species name at the correct evolution stage for `level`."""
    data = GenData.from_gen(gen)
    current = species.lower().replace(" ", "").replace("-", "")
    while True:
        entry = data.pokedex.get(current, {})
        evos: list[str] = entry.get("evos", [])
        if not evos:
            break
        next_key = evos[0].lower()
        next_entry = data.pokedex.get(next_key, {})
        evo_level: int | None = next_entry.get("evoLevel")
        if evo_level is None or level < evo_level:
            break
        current = next_key
    return str(data.pokedex.get(current, {}).get("name", species))


def learnset_at_level(
    species: str,
    level: int,
    gen: int = 4,
    n_moves: int = 4,
) -> list[str]:
    """
    Return up to `n_moves` moves the species knows at `level` in `gen`,
    using the most recently learned level-up moves.
    """
    data = GenData.from_gen(gen)
    key = species.lower().replace(" ", "").replace("-", "")
    raw: object = data.learnset.get(key, {}).get("learnset", {})
    if not isinstance(raw, dict):
        return []
    learnset = cast(dict[str, list[str]], raw)

    prefix = f"{gen}L"
    learned: list[tuple[int, str]] = []
    for move_id, sources in learnset.items():
        for src in sources:
            if src.startswith(prefix):
                move_level = int(src[len(prefix):])
                if move_level <= level:
                    learned.append((move_level, move_id))
                    break

    learned.sort(key=lambda x: x[0], reverse=True)
    move_ids = [mid for _, mid in learned[:n_moves]]
    return [str(data.moves.get(m, {}).get("name", m)) for m in move_ids]


# ---------------------------------------------------------------------------
# Core simulation
# ---------------------------------------------------------------------------


def _make_bots(
    player_team: str,
    npc_team: str,
    player_strategy: Strategy,
) -> tuple[PlayerBot, NpcBot]:
    tag = uuid.uuid4().hex[:8]
    player = PlayerBot(
        strategy=player_strategy,
        account_configuration=AccountConfiguration(f"player-{tag}", None),
        server_configuration=LocalhostServerConfiguration,
        battle_format=_BATTLE_FORMAT,
        team=player_team,
        max_concurrent_battles=50,
    )
    npc = NpcBot(
        account_configuration=AccountConfiguration(f"npc-{tag}", None),
        server_configuration=LocalhostServerConfiguration,
        battle_format=_BATTLE_FORMAT,
        team=npc_team,
        max_concurrent_battles=50,
    )
    return player, npc


async def simulate_matchup(
    player_team: str,
    npc_name: str,
    game: str = "brilliant_diamond",
    n_simulations: int = 1000,
    player_strategy: Strategy = Strategy.SMART,
) -> SimulationResult:
    """
    Run up to `n_simulations` battles between `player_team` and `npc_name`,
    stopping early once the 95% CI width drops below 0.05.
    """
    npc_team = trainer_showdown_team(game, npc_name)
    player, npc = _make_bots(player_team, npc_team, player_strategy)

    completed = 0
    while completed < n_simulations:
        batch = min(_BATCH_SIZE, n_simulations - completed)
        await player.battle_against(npc, n_battles=batch)
        completed += batch

        wins = player.n_won_battles
        lo, hi = _wilson_ci(wins, completed)
        if hi - lo < _EARLY_STOP_CI_WIDTH:
            break

    wins = player.n_won_battles
    total = wins + player.n_lost_battles
    win_rate = wins / total if total > 0 else 0.0
    ci = _wilson_ci(wins, total)

    remaining_counts: list[int] = []
    remaining_hp: list[float] = []
    for battle in player.battles.values():
        if battle.won:
            alive = [p for p in battle.team.values() if not p.fainted]
            remaining_counts.append(len(alive))
            if alive:
                remaining_hp.append(
                    sum(p.current_hp_fraction for p in alive) / len(alive)
                )

    return SimulationResult(
        win_rate=win_rate,
        confidence_interval_95=ci,
        total_simulations=total,
        avg_remaining_pokemon=(
            sum(remaining_counts) / len(remaining_counts) if remaining_counts else 0.0
        ),
        avg_remaining_hp_pct=(
            sum(remaining_hp) / len(remaining_hp) if remaining_hp else 0.0
        ),
    )


# ---------------------------------------------------------------------------
# Level finder
# ---------------------------------------------------------------------------


async def find_win_level(
    species: str,
    npc_name: str,
    game: str = "brilliant_diamond",
    win_threshold: float = 0.75,
    min_level: int = 1,
    max_level: int = 100,
    n_simulations: int = 200,
    player_strategy: Strategy = Strategy.SMART,
) -> LevelResult:
    """
    Binary search for the minimum level at which `species` exceeds
    `win_threshold` win rate against `npc_name`.

    Automatically resolves the correct evolution at each candidate level.
    """

    async def _probe(level: int) -> float:
        evolved = resolve_evolution(species, level)
        moves = learnset_at_level(evolved, level)
        if not moves:
            return 0.0
        team = team_to_showdown([{
            "species": evolved,
            "level": level,
            "moves": moves,
        }])
        result = await simulate_matchup(
            player_team=team,
            npc_name=npc_name,
            game=game,
            n_simulations=n_simulations,
            player_strategy=player_strategy,
        )
        return result.win_rate

    # Check bounds first to avoid unnecessary binary search iterations
    if await _probe(max_level) < win_threshold:
        level = max_level
    elif await _probe(min_level) >= win_threshold:
        level = min_level
    else:
        lo, hi = min_level, max_level
        while lo < hi:
            mid = (lo + hi) // 2
            if await _probe(mid) >= win_threshold:
                hi = mid
            else:
                lo = mid + 1
        level = lo

    evolved = resolve_evolution(species, level)
    moves = learnset_at_level(evolved, level)
    team = team_to_showdown([{"species": evolved, "level": level, "moves": moves}])
    final = await simulate_matchup(
        player_team=team,
        npc_name=npc_name,
        game=game,
        n_simulations=n_simulations,
        player_strategy=player_strategy,
    )

    return LevelResult(
        level=level,
        species=evolved,
        moves=moves,
        win_rate=final.win_rate,
        confidence_interval_95=final.confidence_interval_95,
        total_simulations=final.total_simulations,
    )


# ---------------------------------------------------------------------------
# Team XP finder
# ---------------------------------------------------------------------------


@dataclass
class TeamXPResult:
    npc_name: str
    target_win_rate: float
    achieved_win_rate: float
    confidence_interval_95: tuple[float, float]
    level_delta: int
    target_levels: dict[str, int]
    xp_per_pokemon: dict[str, int]
    total_xp: int


def _growth_rate(species: str, gen: int = 4) -> str:
    data = GenData.from_gen(gen)
    key = species.lower().replace(" ", "").replace("-", "")
    entry = data.pokedex.get(key, {})
    return str(entry.get("growthRate", "Medium Fast"))


def _xp_at_level(level: int, growth_rate: str) -> int:
    """Total XP accumulated to reach `level` from level 1."""
    n = level
    if growth_rate == "Fast":
        return 4 * n ** 3 // 5
    if growth_rate == "Medium Fast":
        return n ** 3
    if growth_rate == "Medium Slow":
        return math.floor(6 * n ** 3 / 5 - 15 * n ** 2 / 2 + 100 * n / 3 - 140 / 3)
    if growth_rate == "Slow":
        return 5 * n ** 3 // 4
    if growth_rate == "Erratic":
        if n <= 50:
            return math.floor(n ** 3 * (100 - n) / 50)
        if n <= 68:
            return math.floor(n ** 3 * (150 - n) / 100)
        if n <= 98:
            return math.floor(n ** 3 * ((1911 - 10 * n) // 3) / 500)
        return math.floor(n ** 3 * (160 - n) / 100)
    if growth_rate == "Fluctuating":
        if n <= 15:
            return math.floor(n ** 3 * ((n + 1) // 3 + 24) / 50)
        if n <= 36:
            return math.floor(n ** 3 * (n + 14) / 50)
        return math.floor(n ** 3 * (n // 2 + 32) / 50)
    return n ** 3  # fallback: Medium Fast


def _level_at_xp(total_xp: int, growth_rate: str) -> int:
    """Return the level a Pokemon reaches after accumulating `total_xp` XP."""
    lo, hi = 1, 100
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if _xp_at_level(mid, growth_rate) <= total_xp:
            lo = mid
        else:
            hi = mid - 1
    return lo


def apply_xp_grant(team: list[dict[str, Any]], xp_grant: int) -> list[dict[str, Any]]:
    """Return team with each Pokemon leveled up by gaining `xp_grant` XP."""
    result = []
    for p in team:
        species = cast(str, p["species"])
        cur_level = cast(int, p["level"])
        gr = _growth_rate(species)
        new_level = min(100, _level_at_xp(_xp_at_level(cur_level, gr) + xp_grant, gr))
        result.append({**p, "level": new_level})
    return result


async def simulate_team_at_xp(
    team: list[dict[str, Any]],
    xp_grant: int,
    npc_name: str,
    game: str = "brilliant_diamond",
    n_simulations: int = 200,
    player_strategy: Strategy = Strategy.SMART,
) -> SimulationResult:
    """Simulate team after applying xp_grant XP to each Pokemon."""
    return await simulate_matchup(
        player_team=team_to_showdown(apply_xp_grant(team, xp_grant)),
        npc_name=npc_name,
        game=game,
        n_simulations=n_simulations,
        player_strategy=player_strategy,
    )


async def find_team_xp(
    team: list[dict[str, Any]],
    npc_name: str,
    game: str = "brilliant_diamond",
    win_threshold: float = 0.60,
    max_xp_per_mon: int = 1_250_000,
    n_simulations: int = 200,
    player_strategy: Strategy = Strategy.SMART,
) -> TeamXPResult:
    """
    Binary search for the minimum equal XP grant per Pokemon that achieves
    win_threshold against npc_name.

    Each Pokemon receives the same XP amount; their resulting levels differ
    based on their individual growth rates.
    """

    async def _probe(xp_grant: int) -> float:
        return (await simulate_team_at_xp(
            team, xp_grant, npc_name, game, n_simulations, player_strategy
        )).win_rate

    if await _probe(0) >= win_threshold:
        xp_grant = 0
    elif await _probe(max_xp_per_mon) < win_threshold:
        xp_grant = max_xp_per_mon
    else:
        lo, hi = 0, max_xp_per_mon
        while hi - lo > 1000:
            mid = (lo + hi) // 2
            if await _probe(mid) >= win_threshold:
                hi = mid
            else:
                lo = mid + 1
        xp_grant = hi

    boosted = apply_xp_grant(team, xp_grant)
    final = await simulate_matchup(
        player_team=team_to_showdown(boosted),
        npc_name=npc_name,
        game=game,
        n_simulations=n_simulations,
        player_strategy=player_strategy,
    )

    # Probe noise can cause the confirmation sim to land below threshold even
    # when the search said we were there. Retry upward until we actually hit it
    # or exhaust the search space.
    if final.win_rate < win_threshold and xp_grant < max_xp_per_mon:
        lo, hi = xp_grant, max_xp_per_mon
        while hi - lo > 1000:
            mid = (lo + hi) // 2
            if await _probe(mid) >= win_threshold:
                hi = mid
            else:
                lo = mid + 1
        xp_grant = hi
        boosted = apply_xp_grant(team, xp_grant)
        final = await simulate_matchup(
            player_team=team_to_showdown(boosted),
            npc_name=npc_name,
            game=game,
            n_simulations=n_simulations,
            player_strategy=player_strategy,
        )

    xp_per = {cast(str, p["species"]): xp_grant for p in team}
    target_levels = {
        cast(str, b["species"]): cast(int, b["level"]) for b in boosted
    }
    level_delta = max(
        cast(int, b["level"]) - cast(int, p["level"])
        for b, p in zip(boosted, team)
    )

    return TeamXPResult(
        npc_name=npc_name,
        target_win_rate=win_threshold,
        achieved_win_rate=final.win_rate,
        confidence_interval_95=final.confidence_interval_95,
        level_delta=level_delta,
        target_levels=target_levels,
        xp_per_pokemon=xp_per,
        total_xp=xp_grant,
    )
