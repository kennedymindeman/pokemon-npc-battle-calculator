"""
Simulate the user's team against each BDSP Elite Four member and Cynthia.

Usage:
    # Start Showdown first:
    #   node backend/showdown/pokemon-showdown start --no-security
    python -m backend.run_e4
    python -m backend.run_e4 backend/teams/bdsp_team_mamoswine.json
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

from backend.sim_runner import simulate_matchup
from backend.team_builder import team_to_showdown

_DEFAULT_TEAM = Path(__file__).parent / "teams" / "bdsp_team.json"
_E4_ORDER = ["Aaron", "Bertha", "Flint", "Lucian", "Cynthia"]
_N_SIMS = 300


async def main() -> None:
    team_file = Path(sys.argv[1]) if len(sys.argv) > 1 else _DEFAULT_TEAM
    team_data: list[dict[str, object]] = json.loads(team_file.read_text())
    player_team = team_to_showdown(team_data)
    print(f"Team: {team_file.stem}")

    print("Player team:")
    for mon in team_data:
        print(f"  {mon['species']} Lv{mon['level']} ({mon['nature']})")
    print()

    results: list[tuple[str, float, tuple[float, float], float, float]] = []

    for trainer in _E4_ORDER:
        print(f"Simulating vs {trainer} ({_N_SIMS} battles)...", flush=True)
        result = await simulate_matchup(
            player_team=player_team,
            npc_name=trainer,
            game="brilliant_diamond",
            n_simulations=_N_SIMS,
        )
        lo, hi = result.confidence_interval_95
        results.append((
            trainer,
            result.win_rate,
            result.confidence_interval_95,
            result.avg_remaining_pokemon,
            result.avg_remaining_hp_pct,
        ))
        print(
            f"  Win rate: {result.win_rate:.1%}  "
            f"95% CI [{lo:.1%}, {hi:.1%}]  "
            f"(n={result.total_simulations})"
        )
        if result.win_rate > 0:
            print(
                f"  On wins: avg {result.avg_remaining_pokemon:.1f} Pokemon left, "
                f"{result.avg_remaining_hp_pct:.1%} avg HP"
            )
        print()

    print("=" * 50)
    print("Summary")
    print("=" * 50)
    gauntlet_prob = 1.0
    for trainer, win_rate, (lo, hi), _, _ in results:
        gauntlet_prob *= win_rate
        print(f"  {trainer:<10} {win_rate:>6.1%}  [{lo:.1%}–{hi:.1%}]")
    print(f"\n  Estimated gauntlet win rate (product): {gauntlet_prob:.1%}")
    print("  (Assumes independent fights; ignores HP/PP carry between battles)")


if __name__ == "__main__":
    asyncio.run(main())
