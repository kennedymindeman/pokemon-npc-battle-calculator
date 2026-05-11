import random
from typing import Any

from poke_env.battle.abstract_battle import AbstractBattle
from poke_env.battle.battle import Battle
from poke_env.battle.move import Move
from poke_env.battle.move_category import MoveCategory
from poke_env.battle.pokemon import Pokemon
from poke_env.player.battle_order import BattleOrder, SingleBattleOrder
from poke_env.player.player import Player


class NpcBot(Player):
    """
    Mimics BDSP in-game trainer AI using a priority-scoring system.

    Each available move starts at score 10. Lower score = more likely chosen.
    Modifications (toggled per trainer class via ai_modifications):

      1 — Status restriction: +5 to moves that only inflict status when the
          opponent already has a status condition.
      3 — Type effectiveness: -1 for super-effective, +1 for not-very-effective.
          (Modification 2, second-turn preference, is not yet implemented.)

    NPCs never switch voluntarily.
    """

    # Maps trainer class names to the modifications they use.
    AI_LEVELS: dict[str, set[int]] = {
        "gym_leader": {1, 3},
        "elite_four": {1, 3},
        "champion": {1, 3},
        "rival": {1, 3},
        "named_trainer": {3},
        "route_trainer": {3},
        "default": {3},
    }

    def __init__(
        self,
        ai_modifications: set[int] | None = None,
        full_restores: int = 0,
        **kwargs: Any,
    ) -> None:
        self._ai_mods = ai_modifications if ai_modifications is not None else {1, 3}
        self._full_restore_template = full_restores
        self._full_restores_remaining: dict[str, int] = {}
        super().__init__(**kwargs)  # type: ignore[arg-type]

    # E4 and Champion use 2 Full Restores per battle in BDSP.
    _FULL_RESTORES: dict[str, int] = {
        "elite_four": 2,
        "champion": 2,
    }

    @classmethod
    def for_trainer_class(cls, trainer_class: str, **kwargs: Any) -> "NpcBot":
        mods = cls.AI_LEVELS.get(trainer_class, cls.AI_LEVELS["default"])
        restores = cls._FULL_RESTORES.get(trainer_class, 0)
        return cls(ai_modifications=mods, full_restores=restores, **kwargs)  # type: ignore[arg-type]

    def _remaining_full_restores(self, battle: Battle) -> int:
        return self._full_restores_remaining.setdefault(
            battle.battle_tag, self._full_restore_template
        )

    def _score_move(self, move: Move, opponent: Pokemon | None) -> int:
        score = 10

        if 1 in self._ai_mods:
            if (
                move.category == MoveCategory.STATUS
                and move.status is not None
                and opponent is not None
                and opponent.status is not None
            ):
                score += 5

        if 3 in self._ai_mods and opponent is not None:
            multiplier = opponent.damage_multiplier(move)
            if multiplier > 1:
                score -= 1
            elif 0 < multiplier < 1:
                score += 1

        return score

    def choose_move(self, battle: AbstractBattle) -> BattleOrder:
        assert isinstance(battle, Battle)

        active = battle.active_pokemon
        if (
            active is not None
            and not active.fainted
            and self._remaining_full_restores(battle) > 0
            and (active.current_hp_fraction < 0.5 or active.status is not None)
        ):
            self._full_restores_remaining[battle.battle_tag] -= 1
            return SingleBattleOrder(order="/choose item fullrestore")

        if not battle.available_moves:
            return self.choose_random_move(battle)

        opponent = battle.opponent_active_pokemon
        scored = [(move, self._score_move(move, opponent)) for move in battle.available_moves]
        best_score = min(s for _, s in scored)
        candidates = [move for move, s in scored if s == best_score]

        return self.create_order(random.choice(candidates))
