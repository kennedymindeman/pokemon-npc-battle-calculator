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

from backend.sim_runner import TeamXPResult, find_team_xp, simulate_team_at_xp

_DEFAULT_TEAM = Path(__file__).parent / "teams" / "bdsp_team_weavile.json"
_E4_ORDER = ["Aaron", "Bertha", "Flint", "Lucian", "Cynthia"]


def _fmt_xp(n: int) -> str:
    return f"{n:,}"


async def main(team_file: Path, trainers: list[str], threshold: float) -> None:
    team: list[dict[str, object]] = json.loads(team_file.read_text())

    print(f"Team: {team_file.stem}")
    print(f"Target win rate: {threshold:.0%}\n")

    # Phase 1: find minimum XP required to beat each trainer individually
    individual: list[tuple[str, TeamXPResult]] = []
    for trainer in trainers:
        print(f"--- {trainer} ---")
        result = await find_team_xp(
            team=team,
            npc_name=trainer,
            win_threshold=threshold,
            n_simulations=200,
        )
        individual.append((trainer, result))

        lo, hi = result.confidence_interval_95
        xp = result.total_xp

        if result.level_delta == 0:
            print(f"  Already winning: {result.achieved_win_rate:.1%}  [{lo:.1%}–{hi:.1%}] — no XP needed.")
        else:
            note = " (below target)" if result.achieved_win_rate < threshold else ""
            print(f"  Grind {_fmt_xp(xp)} XP → {result.achieved_win_rate:.1%}  [{lo:.1%}–{hi:.1%}]{note}")
        print(f"  {'Pokemon':<14} {'Level':>8} {'→':>3} {'Target':>8}   {'+Levels':>8}")
        print(f"  {'-'*46}")
        for mon in team:
            species = str(mon["species"])
            cur = int(str(mon["level"]))
            tgt = result.target_levels[species]
            print(f"  {species:<14} {cur:>8} {'→':>3} {tgt:>8}   {f'+{tgt - cur}':>8}")
        print()

    if len(individual) <= 1:
        return

    # Phase 2: find hardest trainer (most XP required)
    max_xp = max(r.total_xp for _, r in individual)
    max_trainer = next(t for t, r in individual if r.total_xp == max_xp)

    # Phase 3: rerun trainers that needed less XP at the max level
    print(f"--- Sequential run at {_fmt_xp(max_xp)} XP (required for {max_trainer}) ---")
    seq_p = 1.0
    parts = []
    for trainer, result in individual:
        if result.total_xp < max_xp:
            sim = await simulate_team_at_xp(team, max_xp, trainer, n_simulations=200)
            win_rate = sim.win_rate
        else:
            win_rate = result.achieved_win_rate
        seq_p *= win_rate
        parts.append(f"{trainer} {win_rate:.1%}")
    print(f"  {' × '.join(parts)}")
    print(f"  = {seq_p:.1%} chance of clearing all {len(individual)}")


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
