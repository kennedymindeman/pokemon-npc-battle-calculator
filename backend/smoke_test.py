"""
Smoke test: two random bots fight one Gen 4 battle on a local Showdown server.

Before running:
    node backend/showdown/pokemon-showdown start --no-security &

Then:
    python backend/smoke_test.py
"""

import asyncio
from poke_env import AccountConfiguration, LocalhostServerConfiguration
from poke_env.player import RandomPlayer


async def main():
    p1 = RandomPlayer(
        account_configuration=AccountConfiguration("smoketest-p1", None),
        server_configuration=LocalhostServerConfiguration,
        battle_format="gen4randombattle",
    )
    p2 = RandomPlayer(
        account_configuration=AccountConfiguration("smoketest-p2", None),
        server_configuration=LocalhostServerConfiguration,
        battle_format="gen4randombattle",
    )

    print("Running 1 battle...")
    await p1.battle_against(p2, n_battles=1)

    winner = "p1" if p1.n_won_battles == 1 else "p2"
    print(f"Done. Winner: {winner}")
    print(f"p1 record: {p1.n_won_battles}W / {p1.n_lost_battles}L")


if __name__ == "__main__":
    asyncio.run(main())
