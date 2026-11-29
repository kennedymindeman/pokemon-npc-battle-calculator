"""Tests for the pure (no Showdown server) functions in backend/sim_runner.py."""

import pytest
from backend.sim_runner import _wilson_ci, _xp_at_level, _xp_needed


class TestWilsonCI:
    def test_no_samples(self):
        assert _wilson_ci(0, 0) == (0.0, 1.0)

    def test_all_wins(self):
        lo, hi = _wilson_ci(100, 100)
        assert lo > 0.96
        assert hi == pytest.approx(1.0)

    def test_no_wins(self):
        lo, hi = _wilson_ci(0, 100)
        assert lo == pytest.approx(0.0)
        assert hi < 0.04

    def test_fifty_percent(self):
        lo, hi = _wilson_ci(50, 100)
        assert lo == pytest.approx(0.4038, abs=1e-3)
        assert hi == pytest.approx(0.5962, abs=1e-3)

    def test_bounds_clamped(self):
        lo, hi = _wilson_ci(1, 1)
        assert lo >= 0.0
        assert hi <= 1.0

    def test_wider_with_fewer_samples(self):
        lo10, hi10 = _wilson_ci(5, 10)
        lo100, hi100 = _wilson_ci(50, 100)
        assert (hi10 - lo10) > (hi100 - lo100)


class TestXPAtLevel:
    def test_medium_fast_level_100(self):
        assert _xp_at_level(100, "Medium Fast") == 1_000_000

    def test_slow_level_100(self):
        assert _xp_at_level(100, "Slow") == 1_250_000

    def test_fast_level_100(self):
        assert _xp_at_level(100, "Fast") == 800_000

    def test_medium_slow_level_100(self):
        assert _xp_at_level(100, "Medium Slow") == 1_128_286

    def test_erratic_breakpoint_50(self):
        assert _xp_at_level(50, "Erratic") == 125_000

    def test_erratic_breakpoint_68(self):
        assert _xp_at_level(68, "Erratic") == 257_834

    def test_fluctuating_breakpoint_15(self):
        assert _xp_at_level(15, "Fluctuating") == 1_957

    def test_unknown_growth_rate_falls_back_to_medium_fast(self):
        assert _xp_at_level(10, "???") == _xp_at_level(10, "Medium Fast")

    def test_medium_fast_small_level(self):
        assert _xp_at_level(10, "Medium Fast") == 1_000


class TestXPNeeded:
    def test_level_up_medium_fast(self):
        # 55^3 - 50^3 = 166375 - 125000
        assert _xp_needed("Machop", 50, 55) == 41_375

    def test_same_level_zero(self):
        assert _xp_needed("Machop", 50, 50) == 0

    def test_downgrade_zero(self):
        assert _xp_needed("Machop", 55, 50) == 0

    def test_single_level(self):
        assert _xp_needed("Machop", 99, 100) == _xp_at_level(100, "Medium Fast") - _xp_at_level(99, "Medium Fast")
