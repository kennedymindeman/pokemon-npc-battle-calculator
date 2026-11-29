"""Tests for the Gen 4 stat formula in backend/stat_calc.py."""

import pytest
from backend.stat_calc import NATURE_MODIFIERS, _calc_stat, _solve_x, _split_x, reverse_engineer

# Cynthia's Garchomp: level 62, Jolly, 252 Atk / 4 HP / 252 Spe, SpA IV=0
_GARCHOMP_BASE = {"hp": 108, "atk": 130, "def": 95, "spa": 80, "spd": 85, "spe": 102}
_GARCHOMP_OBSERVED = {"hp": 225, "atk": 224, "def": 142, "spa": 93, "spd": 129, "spe": 207}


class TestCalcStat:
    def test_hp(self):
        # x = IV(31) + floor(EV(4)/4) = 32
        assert _calc_stat(108, 32, 62, 1.0, True) == 225

    def test_non_hp_neutral_nature(self):
        # x = 31 + 63 = 94 (252 EVs), nature 1.0
        assert _calc_stat(130, 94, 62, 1.0, False) == 224

    def test_nature_boost(self):
        # Jolly +Spe: nature modifier 1.1
        assert _calc_stat(102, 94, 62, 1.1, False) == 207

    def test_nature_penalty(self):
        # Jolly -SpA: nature modifier 0.9, IV=0 EV=0 → x=0
        assert _calc_stat(80, 0, 62, 0.9, False) == 93

    def test_x_zero_hp(self):
        # Minimum possible HP contribution (x=0, low level)
        assert _calc_stat(45, 0, 5, 1.0, True) == 19


class TestSolveX:
    def test_hp(self):
        # x=31 and x=32 both produce 225 due to floor; _solve_x returns the minimum.
        assert _solve_x(225, 108, 62, 1.0, True) == 31

    def test_non_hp(self):
        assert _solve_x(224, 130, 62, 1.0, False) == 94

    def test_zero_x(self):
        assert _solve_x(93, 80, 62, 0.9, False) == 0

    def test_invalid_raises(self):
        with pytest.raises(ValueError):
            _solve_x(999, 100, 50, 1.0, False)


class TestSplitX:
    def test_low_x_all_iv(self):
        assert _split_x(10) == (10, 0)

    def test_max_iv(self):
        assert _split_x(31) == (31, 0)

    def test_overflow_to_ev(self):
        # x=94 → iv=31, ev=(94-31)*4=252
        assert _split_x(94) == (31, 252)

    def test_one_ev_bracket(self):
        # x=32 → iv=31, ev=4
        assert _split_x(32) == (31, 4)


class TestReverseEngineer:
    def test_roundtrip_garchomp(self):
        """IVs+EVs from reverse_engineer must reproduce the observed stats exactly."""
        mods = NATURE_MODIFIERS["Jolly"]
        ivs, evs = reverse_engineer(_GARCHOMP_BASE, 62, "Jolly", _GARCHOMP_OBSERVED)
        for stat, expected in _GARCHOMP_OBSERVED.items():
            x = ivs[stat] + evs[stat] // 4
            mod = mods.get(stat, 1.0)
            assert _calc_stat(_GARCHOMP_BASE[stat], x, 62, mod, stat == "hp") == expected

    def test_roundtrip_neutral_nature(self):
        """Roundtrip holds even when floor ambiguity means minimum x < 31."""
        base = {"hp": 65, "atk": 65, "def": 60, "spa": 65, "spd": 65, "spe": 65}
        observed = {s: _calc_stat(base[s], 31, 50, 1.0, s == "hp") for s in base}
        ivs, evs = reverse_engineer(base, 50, "Hardy", observed)
        for stat, expected in observed.items():
            x = ivs[stat] + evs[stat] // 4
            assert _calc_stat(base[stat], x, 50, 1.0, stat == "hp") == expected

    def test_minimum_x_preferred(self):
        """_solve_x returns the smallest x that satisfies the equation (floor ambiguity)."""
        # x=31 and x=32 both give HP=225 for Garchomp at lv62 — code returns 31
        ivs, evs = reverse_engineer(_GARCHOMP_BASE, 62, "Jolly", {"hp": _GARCHOMP_OBSERVED["hp"]})
        assert ivs["hp"] + evs["hp"] // 4 == 31  # minimum x, not necessarily the true x
