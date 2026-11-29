"""Tests for Showdown export formatting in backend/team_builder.py."""

from backend.team_builder import _pokemon_to_showdown, team_to_showdown


class TestPokemonToShowdown:
    def test_species_with_item(self):
        mon = {"species": "Garchomp", "item": "Lum Berry", "moves": ["Earthquake"]}
        assert _pokemon_to_showdown(mon).startswith("Garchomp @ Lum Berry")

    def test_species_without_item(self):
        mon = {"species": "Garchomp", "moves": ["Earthquake"]}
        first_line = _pokemon_to_showdown(mon).splitlines()[0]
        assert first_line == "Garchomp"
        assert "@" not in first_line

    def test_level_included(self):
        mon = {"species": "Pikachu", "level": 55, "moves": ["Thunderbolt"]}
        assert "Level: 55" in _pokemon_to_showdown(mon)

    def test_ability_included(self):
        mon = {"species": "Pikachu", "ability": "Static", "moves": ["Thunderbolt"]}
        assert "Ability: Static" in _pokemon_to_showdown(mon)

    def test_evs_omitted_when_all_zero(self):
        mon = {"species": "Pikachu", "evs": {"atk": 0, "spe": 0}, "moves": ["Thunderbolt"]}
        assert "EVs:" not in _pokemon_to_showdown(mon)

    def test_evs_included_when_nonzero(self):
        mon = {"species": "Garchomp", "evs": {"atk": 252, "spe": 252, "hp": 4}, "moves": []}
        output = _pokemon_to_showdown(mon)
        assert "EVs:" in output
        assert "252 ATK" in output

    def test_ivs_omitted_when_all_31(self):
        mon = {"species": "Pikachu", "ivs": {"hp": 31, "atk": 31}, "moves": []}
        assert "IVs:" not in _pokemon_to_showdown(mon)

    def test_ivs_included_when_not_31(self):
        mon = {"species": "Garchomp", "ivs": {"spa": 0}, "moves": []}
        output = _pokemon_to_showdown(mon)
        assert "IVs:" in output
        assert "0 SPA" in output

    def test_moves_listed(self):
        mon = {"species": "Garchomp", "moves": ["Earthquake", "Dragon Rush", "Fire Fang", "Swords Dance"]}
        output = _pokemon_to_showdown(mon)
        assert "- Earthquake" in output
        assert "- Dragon Rush" in output
        assert "- Swords Dance" in output

    def test_nature_included(self):
        mon = {"species": "Garchomp", "nature": "Jolly", "moves": []}
        assert "Jolly Nature" in _pokemon_to_showdown(mon)


class TestTeamToShowdown:
    def test_two_pokemon_separated_by_blank_line(self):
        team = [
            {"species": "Pikachu", "moves": ["Thunderbolt"]},
            {"species": "Garchomp", "moves": ["Earthquake"]},
        ]
        output = team_to_showdown(team)
        assert "\n\n" in output
        parts = output.split("\n\n")
        assert len(parts) == 2
        assert parts[0].startswith("Pikachu")
        assert parts[1].startswith("Garchomp")

    def test_single_pokemon(self):
        team = [{"species": "Snorlax", "moves": ["Body Slam"]}]
        output = team_to_showdown(team)
        assert "\n\n" not in output
        assert output.startswith("Snorlax")
