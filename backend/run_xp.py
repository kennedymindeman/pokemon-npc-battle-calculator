"""
Find how much XP is needed to hit a target win rate against each E4 member.

Usage:
    python -m backend.run_xp                                # 60% threshold, Weavile team
    python -m backend.run_xp --team backend/teams/bdsp_team_weavile.json --threshold 0.75
    python -m backend.run_xp --trainer Cynthia --threshold 0.50
"""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from backend.sim_runner import find_team_xp

_DEFAULT_TEAM = Path(__file__).parent / "teams" / "bdsp_team_weavile.json"
_E4_ORDER = ["Aaron", "Bertha", "Flint", "Lucian", "Cynthia"]


def _fmt_xp(n: int) -> str:
    return f"{n:,}"


async def main(team_file: Path, trainers: list[str], threshold: float) -> None:
    team: list[dict[str, object]] = json.loads(team_file.read_text())

    print(f"Team: {team_file.stem}")
    print(f"Target win rate: {threshold:.0%}\n")

    for trainer in trainers:
        print(f"--- {trainer} ---")
        result = await find_team_xp(
            team=team,
            npc_name=trainer,
            win_threshold=threshold,
            n_simulations=200,
        )

        if result.level_delta == 0:
            print(f"  Already at {result.achieved_win_rate:.1%} — no XP needed.\n")
            continue

        if result.achieved_win_rate < threshold:
            print(
                f"  Could not reach {threshold:.0%} within +{result.level_delta} levels "
                f"(got {result.achieved_win_rate:.1%}). Team may need a composition change.\n"
            )
            continue

        lo, hi = result.confidence_interval_95
        print(f"  Need +{result.level_delta} levels → {result.achieved_win_rate:.1%}  [{lo:.1%}–{hi:.1%}]")
        print(f"  {'Pokemon':<14} {'Level':>8} {'→':>3} {'Target':>8}   {'XP needed':>12}")
        print(f"  {'-'*52}")
        for mon in team:
            species = str(mon["species"])
            cur = int(str(mon["level"]))
            tgt = result.target_levels[species]
            xp = result.xp_per_pokemon[species]
            print(f"  {species:<14} {cur:>8} {'→':>3} {tgt:>8}   {_fmt_xp(xp):>12}")
        print(f"  {'Total XP needed':<36} {_fmt_xp(result.total_xp):>12}")
        print()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--team", type=Path, default=_DEFAULT_TEAM)
    parser.add_argument(
        "--trainer",
        nargs="+",
        default=_E4_ORDER,
        help="One or more trainer names (default: all E4 + Cynthia)",
    )
    parser.add_argument("--threshold", type=float, default=0.60)
    args = parser.parse_args()

    asyncio.run(main(args.team, args.trainer, args.threshold))
