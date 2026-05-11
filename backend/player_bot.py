import enum
from dataclasses import dataclass, field
from typing import Any

from poke_env.battle.abstract_battle import AbstractBattle
from poke_env.battle.battle import Battle
from poke_env.battle.move import Move
from poke_env.battle.pokemon import Pokemon
from poke_env.player.baselines import SimpleHeuristicsPlayer
from poke_env.player.battle_order import SingleBattleOrder


@dataclass
class TrainerBag:
    """Items the player can use during battle. Each count resets per battle."""
    full_restores: int = 0
    hyper_potions: int = 0
    super_potions: int = 0
    potions: int = 0


class Strategy(enum.Enum):
    AGGRESSIVE = "AGGRESSIVE"   # Always attack with highest-damage move, no switching
    SMART = "SMART"             # Type-aware + switches on bad matchups (default)
    CONSERVATIVE = "CONSERVATIVE"  # Prioritize safe switches, avoids risky plays


# ---------------------------------------------------------------------------
# Per-trainer knowledge
# ---------------------------------------------------------------------------

@dataclass
class TrainerHints:
    # opponent species → preferred move type name (e.g. "ICE", "FAIRY").
    # Applied when the bot has a move of that type available; overrides generic
    # best-move scoring for that matchup.
    type_bias: dict[str, str] = field(default_factory=dict)

    # Species that use setup moves (Nasty Plot, Swords Dance, Trick Room, etc.)
    # or that become more dangerous when allowed a free turn (Guts + Flame Orb).
    # The bot will never voluntarily switch out while one of these is active.
    setup_threats: frozenset[str] = field(default_factory=frozenset)

    # Species with Mirror Coat or Counter. The bot proactively uses physical
    # moves against these before they reveal the move in battle.
    mirror_coat_users: frozenset[str] = field(default_factory=frozenset)


_TRAINER_HINTS: dict[str, TrainerHints] = {
    "Aaron": TrainerHints(
        type_bias={
            "Dustox":    "FIRE",     # Bug/Poison, fire 2×
            "Beautifly": "FIRE",     # Bug/Flying, fire 2×
            "Vespiquen": "ROCK",     # Bug/Flying, rock 4×
            "Heracross": "FLYING",   # Bug/Fighting, flying 4×
            "Drapion":   "GROUND",   # Poison/Dark, ground 2× (only weakness)
        },
        setup_threats=frozenset({"Heracross"}),  # Guts + Flame Orb — hits harder when burned
    ),
    "Bertha": TrainerHints(
        type_bias={
            "Quagsire":  "GRASS",    # Water/Ground, grass 4×
            "Whiscash":  "GRASS",    # Water/Ground, grass 4×
            "Gastrodon": "GRASS",    # Water/Ground, grass 4×
            "Golem":     "GRASS",    # Rock/Ground, grass 2×
            "Hippowdon": "GRASS",    # Pure Ground, grass 2×
            "Sudowoodo": "WATER",    # Pure Rock, water 2×
        },
        setup_threats=frozenset({"Golem"}),  # Rock Polish sweeper
    ),
    "Flint": TrainerHints(
        type_bias={
            "Rapidash":  "GROUND",   # Fire/Normal → ground 2×
            "Steelix":   "GROUND",   # Steel/Ground → fire or ground 2×; ground accessible via Earthquake
            "Drifblim":  "ELECTRIC", # Ghost/Flying → electric 2×
            "Lopunny":   "FIGHTING", # Normal → fighting 2×
            "Infernape": "GROUND",   # Fire/Fighting → ground 2×
        },
        setup_threats=frozenset({"Drifblim"}),  # Minimize + Baton Pass
        mirror_coat_users=frozenset({"Lopunny"}),
    ),
    "Lucian": TrainerHints(
        type_bias={
            # Mr. Mime is Psychic/Fairy in BDSP: Dark is 1× (Fairy resists), Ghost is 2×
            "Mr. Mime":  "GHOST",
            # Girafarig is Normal/Psychic: Ghost is immune (Normal), Dark is 2× (Psychic)
            "Girafarig": "DARK",
            # Medicham is Fighting/Psychic: Ghost 2× (vs Psychic), Flying 2× (vs Fighting)
            "Medicham":  "GHOST",
            # Alakazam Pure Psychic: Dark 2×
            "Alakazam":  "DARK",
            # Bronzong Steel/Psychic with Levitate: Fire 2× (Steel), immune to Ground
            "Bronzong":  "FIRE",
        },
        # Alakazam: Nasty Plot → fast and lethal at +2 SpA
        # Girafarig + Bronzong: Trick Room setters — must be KO'd before TR goes up
        setup_threats=frozenset({"Alakazam", "Girafarig", "Bronzong"}),
    ),
    "Cynthia": TrainerHints(
        type_bias={
            # Spiritomb Ghost/Dark: Fairy is only real weakness (2× vs Dark, 1× vs Ghost)
            "Spiritomb": "FAIRY",
            # Gastrodon Water/Ground: 4× grass
            "Gastrodon": "GRASS",
            # Roserade Grass/Poison: Fire 2×
            "Roserade":  "FIRE",
            # Lucario Steel/Fighting: Fire 2×, Ground 2× — fire most accessible
            "Lucario":   "FIRE",
            # Garchomp Dragon/Ground: Ice 4×
            "Garchomp":  "ICE",
        },
        # Lucario: Nasty Plot → +2 SpA, then sweeps with Aura Sphere/Dragon Pulse
        # Garchomp: Swords Dance → +2 Atk, then OHKO everything
        setup_threats=frozenset({"Lucario", "Garchomp"}),
        # Milotic: Flame Orb activates Marvel Scale; Mirror Coat doubles back special damage
        mirror_coat_users=frozenset({"Milotic"}),
    ),
}


# ---------------------------------------------------------------------------
# Player bot
# ---------------------------------------------------------------------------

class PlayerBot(SimpleHeuristicsPlayer):
    """
    Represents the player's side of the simulation.

    AGGRESSIVE: picks the highest-damage move every turn, never switches.
    SMART: accounts for type matchups, speed, and switches out when badly outmatched.
    CONSERVATIVE: switches proactively whenever a better matchup exists.

    When npc_name is provided, SMART loads per-trainer hints (setup threats,
    type preferences, mirror coat users) for more targeted play.
    """

    def __init__(
        self,
        strategy: Strategy = Strategy.SMART,
        npc_name: str = "",
        bag: TrainerBag | None = None,
        **kwargs: Any,
    ) -> None:
        self.strategy = strategy
        self._npc_name = npc_name
        self._hints: TrainerHints | None = _TRAINER_HINTS.get(npc_name)
        self._bag_template: TrainerBag = bag or TrainerBag()
        self._bags: dict[str, TrainerBag] = {}
        super().__init__(**kwargs)  # type: ignore[arg-type]

    def _get_bag(self, battle: Battle) -> TrainerBag:
        tag = battle.battle_tag
        if tag not in self._bags:
            t = self._bag_template
            self._bags[tag] = TrainerBag(
                full_restores=t.full_restores,
                hyper_potions=t.hyper_potions,
                super_potions=t.super_potions,
                potions=t.potions,
            )
        return self._bags[tag]

    def _item_to_use(self, active: Pokemon, bag: TrainerBag) -> str | None:
        """Return the Showdown item ID to send, or None to skip item use."""
        if active.current_hp_fraction >= 0.5:
            return None
        missing = active.max_hp - active.current_hp
        has_status = active.status is not None
        # Full Restore heals everything and cures status — prioritise when status present
        # or when the Pokemon is very low and we have it.
        if bag.full_restores > 0 and (has_status or missing > 100):
            return "fullrestore"
        if bag.hyper_potions > 0 and missing > 100:
            return "hyperpotion"
        if bag.super_potions > 0 and missing > 30:
            return "superpotion"
        if bag.potions > 0 and missing > 10:
            return "potion"
        if bag.full_restores > 0:
            return "fullrestore"
        return None

    def _use_item(self, item_id: str, bag: TrainerBag) -> SingleBattleOrder:
        if item_id == "fullrestore":
            bag.full_restores -= 1
        elif item_id == "hyperpotion":
            bag.hyper_potions -= 1
        elif item_id == "superpotion":
            bag.super_potions -= 1
        elif item_id == "potion":
            bag.potions -= 1
        return SingleBattleOrder(order=f"/choose item {item_id}")

    # ------------------------------------------------------------------
    # Shared helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _move_score(move: Move, active: Pokemon, opponent: Pokemon) -> float:
        if move.base_power == 0:
            return 0.0
        stab = 1.5 if move.type in active.types else 1.0
        effectiveness = opponent.damage_multiplier(move)
        # Priority moves (Ice Shard, Mach Punch, etc.) are worth more than
        # their raw base power — going first often decides the outcome.
        priority_bonus = 1.2 if move.priority > 0 else 1.0
        return move.base_power * stab * effectiveness * move.accuracy * priority_bonus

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

    def _biased_move(
        self, battle: Battle, active: Pokemon, opponent: Pokemon
    ) -> Move | None:
        """Return the best move of the trainer-hinted type, or None if unavailable."""
        if not self._hints:
            return None
        preferred = self._hints.type_bias.get(opponent.species)
        if not preferred:
            return None
        candidates = [
            m for m in battle.available_moves
            if m.base_power > 0 and m.type.name.upper() == preferred
        ]
        if not candidates:
            return None
        return max(candidates, key=lambda m: self._move_score(m, active, opponent))

    # ------------------------------------------------------------------
    # Strategy implementations
    # ------------------------------------------------------------------

    # Status moves that are pure recovery — opponent healing is fine to switch on.
    _RECOVERY_MOVES = frozenset({
        "recover", "moonlight", "rest", "softboiled", "synthesis",
        "healbell", "aromatherapy", "slackoff", "milkdrink",
    })

    def _aggressive(self, battle: Battle, active: Pokemon, opponent: Pokemon) -> SingleBattleOrder:
        move = self._best_move(battle, active, opponent)
        return self.create_order(move) if move else self.choose_random_singles_move(battle)

    def _smart(self, battle: Battle, active: Pokemon, opponent: Pokemon) -> SingleBattleOrder:
        matchup = self._estimate_matchup(active, opponent)
        hints = self._hints

        last_opp_move: Move | None = getattr(opponent, "last_move", None)

        # Don't switch when the opponent has ANY offensive stat boost — even +1
        # makes switching dangerous because the incoming Pokemon eats a boosted hit
        # and the sweeper may get another free setup turn.
        opponent_boosted = (
            opponent.boosts.get("atk", 0) >= 1
            or opponent.boosts.get("spa", 0) >= 1
        )

        # Don't switch when the opponent just used a non-damaging, non-recovery
        # move (e.g. Nasty Plot, Swords Dance, Trick Room) — switching hands them
        # a free second boost or field effect.
        opponent_just_set_up = (
            last_opp_move is not None
            and last_opp_move.base_power == 0
            and last_opp_move.id not in self._RECOVERY_MOVES
        )

        # Known setup threats: species that get exponentially more dangerous when
        # given a free turn — never switch out, finish them now.
        is_known_threat = (
            hints is not None and opponent.species in hints.setup_threats
        )

        if (
            not opponent_boosted
            and not opponent_just_set_up
            and not is_known_threat
            and battle.available_switches
            and matchup < self.SWITCH_OUT_MATCHUP_THRESHOLD
        ):
            switch = self._best_switch(battle, opponent)
            if switch and self._estimate_matchup(switch, opponent) > matchup:
                return self.create_order(switch)

        # Prefer physical moves against Mirror Coat users — Mirror Coat reflects
        # special moves back at double damage. Check revealed moveset AND
        # trainer-known users proactively.
        trainer_mc = hints is not None and opponent.species in hints.mirror_coat_users
        opponent_has_mirror_coat = (
            trainer_mc
            or (last_opp_move is not None and last_opp_move.id == "mirrorcoat")
            or any(m.id == "mirrorcoat" for m in opponent.moves.values())
        )
        if opponent_has_mirror_coat:
            physical = [
                m for m in battle.available_moves
                if m.base_power > 0 and m.category.name == "PHYSICAL"
            ]
            if physical:
                return self.create_order(
                    max(physical, key=lambda m: self._move_score(m, active, opponent))
                )

        # Apply trainer-specific type bias before falling back to generic scoring.
        # This ensures the bot uses Ice vs Garchomp, Fairy vs Spiritomb, etc.
        # even when another move might have a marginally higher raw score.
        biased = self._biased_move(battle, active, opponent)
        if biased:
            return self.create_order(biased)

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

        bag = self._get_bag(battle)
        item = self._item_to_use(active, bag)
        if item is not None:
            return self._use_item(item, bag)

        if self.strategy == Strategy.AGGRESSIVE:
            return self._aggressive(battle, active, opponent)
        elif self.strategy == Strategy.SMART:
            return self._smart(battle, active, opponent)
        else:
            return self._conservative(battle, active, opponent)
