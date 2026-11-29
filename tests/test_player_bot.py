"""Tests for item selection logic in backend/player_bot.py (no Showdown server needed)."""

from types import SimpleNamespace
from backend.player_bot import PlayerBot, TrainerBag


def _mon(hp_fraction: float, max_hp: int, status=None) -> SimpleNamespace:
    """Build a minimal Pokemon-like object for _item_to_use tests."""
    return SimpleNamespace(
        current_hp_fraction=hp_fraction,
        max_hp=max_hp,
        current_hp=int(max_hp * hp_fraction),
        status=status,
    )


class TestItemToUse:
    # Call as unbound method so we don't need a real PlayerBot instance.
    _use = staticmethod(PlayerBot._item_to_use)

    def test_healthy_no_item(self):
        assert self._use(None, _mon(0.6, 200), TrainerBag(full_restores=3)) is None

    def test_exactly_half_no_item(self):
        assert self._use(None, _mon(0.5, 200), TrainerBag(full_restores=3)) is None

    def test_status_triggers_full_restore(self):
        bag = TrainerBag(full_restores=1)
        assert self._use(None, _mon(0.3, 200, status="brn"), bag) == "fullrestore"

    def test_large_missing_triggers_full_restore(self):
        # missing = 200 - 60 = 140 > 100
        bag = TrainerBag(full_restores=1)
        assert self._use(None, _mon(0.3, 200), bag) == "fullrestore"

    def test_large_missing_uses_hyper_potion_when_no_full_restore(self):
        bag = TrainerBag(hyper_potions=2)
        assert self._use(None, _mon(0.3, 200), bag) == "hyperpotion"

    def test_medium_missing_uses_super_potion(self):
        # missing = 200 - 120 = 80 (> 30, ≤ 100)
        bag = TrainerBag(super_potions=1)
        assert self._use(None, _mon(0.6, 200), bag) is None  # hp fraction >= 0.5
        # Use hp_fraction below 0.5 with medium missing
        assert self._use(None, _mon(0.49, 200), bag) == "superpotion"

    def test_small_missing_uses_potion(self):
        # missing = 100 - 85 = 15 (> 10)
        bag = TrainerBag(potions=1)
        assert self._use(None, _mon(0.49, 100), bag) == "potion"

    def test_tiny_missing_skips_potion(self):
        # missing = 100 - 95 = 5 (≤ 10)
        bag = TrainerBag(potions=5)
        mon = SimpleNamespace(current_hp_fraction=0.49, max_hp=100, current_hp=95, status=None)
        assert self._use(None, mon, bag) is None

    def test_full_restore_used_as_last_resort_for_small_missing(self):
        # missing=5, only full_restores available — falls through to last clause
        bag = TrainerBag(full_restores=1)
        mon = SimpleNamespace(current_hp_fraction=0.49, max_hp=100, current_hp=95, status=None)
        assert self._use(None, mon, bag) == "fullrestore"

    def test_no_items_returns_none(self):
        assert self._use(None, _mon(0.3, 200), TrainerBag()) is None

    def test_full_restore_decrements_bag(self):
        bag = TrainerBag(full_restores=2)
        mon = _mon(0.3, 200, status="par")
        PlayerBot._use_item(None, "fullrestore", bag)
        assert bag.full_restores == 1

    def test_hyper_potion_decrements_bag(self):
        bag = TrainerBag(hyper_potions=3)
        PlayerBot._use_item(None, "hyperpotion", bag)
        assert bag.hyper_potions == 2
