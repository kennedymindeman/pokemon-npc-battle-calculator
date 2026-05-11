# Pokemon NPC Battle Calculator

Monte Carlo battle simulator for BDSP (Gen 4). Estimates XP/level requirements to beat NPC trainers.

## Quick start

Showdown server must be running before any simulation:
```
node backend/showdown/pokemon-showdown start --no-security
```

Entry points:
```
python -m backend.run_xp --team backend/teams/bdsp_team_weavile.json --trainer Cynthia
python -m backend.run_e4
```

See `docs/architecture.yaml` for which files to edit for any given task.

## Player team JSON

Files in `backend/teams/*.json` — array of Pokemon objects:

```json
{
  "species": "Gyarados",
  "level": 62,
  "moves": ["Waterfall", "Ice Fang", "Crunch", "Dragon Dance"],
  "ability": "Intimidate",
  "item": "Mystic Water",
  "nature": "Hardy",
  "ivs": {"hp": 15, "atk": 15, "def": 15, "spa": 15, "spd": 15, "spe": 15},
  "evs": {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0}
}
```

**Realistic in-game constraints (pre-post-game):**
- IVs: use 15 across all stats (average random; IV checker is mid-game but not actionable without breeding)
- EVs: use 0 unless modeling deliberate EV training (items available at Veilstone Dept Store)
- Natures: use `"Hardy"` (neutral) — Nature Mints require post-game BP
- Items: only items obtainable before the Pokemon League

## NPC data

`backend/npc_data/gen4/brilliant_diamond.json` — all trainers from Roark through Cynthia.

`backend/data/BDSP Trainer Data.xlsx` — source spreadsheet with raw BDSP trainer data (datamine). Use this as the authoritative reference when verifying or updating trainer movesets, EVs, items, or abilities in the JSON.

Key fields per Pokemon: `species`, `level`, `moves`, `ability`, `item`, `nature`, `ivs`, `evs`.

**Known accuracy issues:**
- E4 + Cynthia are fully EV-trained (competitive) per datamine — most EVs still placeholder 0s
- Cynthia's Garchomp EVs are filled in (252 Atk / 252 Spe / 4 HP, 0 SpA IV)
- Cynthia's Roserade uses Sludge Wave (not Sludge Bomb)
- NPC AI mod 2 (second-turn preference) not yet implemented — makes Cynthia slightly easier than reality

## In-battle items

Player items and NPC Full Restores are both simulated. Items resolve before moves (Gen 4 priority).

**Player:** pass `player_bag=TrainerBag(full_restores=2, hyper_potions=5)` to `simulate_matchup()`. Bot uses items when HP < 50%.

**NPC:** E4 members and Cynthia automatically get 2 Full Restores per battle (BDSP datamine). Gym leaders get none.

Supported items: `potion` (+20), `superpotion` (+50), `hyperpotion` (+200), `maxpotion` (full), `fullrestore` (full + cure status). Implemented via a custom `chooseItem()` method patched into the local Showdown server (`dist/sim/side.js`).

## Known simulator limitations

- No X-items or Revives
- `find_team_xp` applies a uniform level delta — inflates output when one Pokemon is underleveled; look at per-Pokemon target levels, not just the delta
- `gen8customgame` format used (needed for newer TMs in BDSP); mechanics are equivalent to Gen 4 for Sinnoh Pokemon
