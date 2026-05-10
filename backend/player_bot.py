import enum
from typing import Any

from poke_env.battle.abstract_battle import AbstractBattle
from poke_env.battle.battle import Battle
from poke_env.battle.move import Move
from poke_env.battle.pokemon import Pokemon
from poke_env.player.baselines import SimpleHeuristicsPlayer
from poke_env.player.battle_order import SingleBattleOrder


class Strategy(enum.Enum):
    AGGRESSIVE = "AGGRESSIVE"   # Always attack with highest-damage move, no switching
    SMART = "SMART"             # Type-aware + switches on bad matchups (default)
    CONSERVATIVE = "CONSERVATIVE"  # Prioritize safe switches, avoids risky plays


class PlayerBot(SimpleHeuristicsPlayer):
    """
    Represents the player's side of the simulation.

    AGGRESSIVE: picks the highest-damage move every turn, never switches.
    SMART: accounts for type matchups, speed, and switches out when badly outmatched.
    CONSERVATIVE: switches proactively whenever a better matchup exists.
    """

    def __init__(self, strategy: Strategy = Strategy.SMART, **kwargs: Any) -> None:
        self.strategy = strategy
        super().__init__(**kwargs)  # type: ignore[arg-type]

    # ------------------------------------------------------------------
    # Shared helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _move_score(move: Move, active: Pokemon, opponent: Pokemon) -> float:
        if move.base_power == 0:
            return 0.0
        stab = 1.5 if move.type in active.types else 1.0
        effectiveness = opponent.damage_multiplier(move)
        return move.base_power * stab * effectiveness * move.accuracy

    @staticmethod
    def _best_move(battle: Battle, active: Pokemon, opponent: Pokemon) -> Move | None:
        if not battle.available_moves:
            return None
        return max(
            battle.available_moves,
            key=lambda m: PlayerBot._move_score(m, active, opponent),
        )

    @staticmethod
    def _best_switch(battle: Battle, opponent: Pokemon) -> Pokemon | None:
        if not battle.available_switches:
            return None
        return max(
            battle.available_switches,
            key=lambda p: SimpleHeuristicsPlayer._estimate_matchup(p, opponent),
        )

    # ------------------------------------------------------------------
    # Strategy implementations
    # ------------------------------------------------------------------

    def _aggressive(self, battle: Battle, active: Pokemon, opponent: Pokemon) -> SingleBattleOrder:
        move = self._best_move(battle, active, opponent)
        return self.create_order(move) if move else self.choose_random_singles_move(battle)

    def _smart(self, battle: Battle, active: Pokemon, opponent: Pokemon) -> SingleBattleOrder:
        matchup = self._estimate_matchup(active, opponent)

        if battle.available_switches and matchup < self.SWITCH_OUT_MATCHUP_THRESHOLD:
            switch = self._best_switch(battle, opponent)
            if switch and self._estimate_matchup(switch, opponent) > matchup:
                return self.create_order(switch)

        move = self._best_move(battle, active, opponent)
        return self.create_order(move) if move else self.choose_random_singles_move(battle)

    def _conservative(self, battle: Battle, active: Pokemon, opponent: Pokemon) -> SingleBattleOrder:
        if battle.available_switches:
            switch = self._best_switch(battle, opponent)
            current_matchup = self._estimate_matchup(active, opponent)
            if switch and self._estimate_matchup(switch, opponent) > current_matchup:
                return self.create_order(switch)

        move = self._best_move(battle, active, opponent)
        return self.create_order(move) if move else self.choose_random_singles_move(battle)

    # ------------------------------------------------------------------
    # Entry point
    # ------------------------------------------------------------------

    def choose_move(self, battle: AbstractBattle) -> SingleBattleOrder:
        assert isinstance(battle, Battle)

        active = battle.active_pokemon
        opponent = battle.opponent_active_pokemon

        if active is None or opponent is None:
            return self.choose_random_singles_move(battle)

        if self.strategy == Strategy.AGGRESSIVE:
            return self._aggressive(battle, active, opponent)
        elif self.strategy == Strategy.SMART:
            return self._smart(battle, active, opponent)
        else:
            return self._conservative(battle, active, opponent)
