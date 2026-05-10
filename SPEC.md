# Pokemon NPC Battle Win Probability Calculator

## Project Overview

A web-based tool that calculates the probability of a player's Pokemon team beating NPC trainers (gym leaders, Elite Four, route trainers) from mainline Pokemon games. The user inputs their team, selects an NPC opponent (or a gauntlet of sequential NPCs), and the tool runs Monte Carlo simulations to produce a win percentage with confidence intervals.

This is a **utility/calculator tool**, not a game. No official Pokemon assets (sprites, music, art) are used. Text data only (species names, move names, stats). All simulation is powered by Pokemon Showdown's battle engine (MIT licensed).

## Architecture

```
pokemon-win-calc/
├── backend/                  # Python + Node.js simulation layer
│   ├── showdown/             # Local Pokemon Showdown server (git submodule)
│   ├── sim_runner.py         # Monte Carlo orchestrator
│   ├── npc_bot.py            # NPC AI policy (mimics in-game AI)
│   ├── player_bot.py         # Player-side AI (heuristic "smart play")
│   ├── team_builder.py       # Parse user team input, build Showdown-format teams
│   ├── npc_data/             # NPC trainer definitions (JSON)
│   │   ├── gen1/
│   │   ├── gen2/
│   │   ├── ...
│   │   └── gen9/
│   └── api.py                # FastAPI server exposing simulation endpoints
├── frontend/                 # React (Vite) web UI
│   ├── src/
│   │   ├── components/
│   │   │   ├── TeamInput.tsx       # Team entry form
│   │   │   ├── NpcSelector.tsx     # Pick game, gym leader, or route
│   │   │   ├── ResultsDisplay.tsx  # Win %, confidence interval, breakdown
│   │   │   └── GauntletMode.tsx    # Sequential NPC battles with HP/PP carry
│   │   ├── App.tsx
│   │   └── main.tsx
│   └── ...
├── scripts/
│   └── scrape_npc_data.py    # One-time: pull NPC teams from Bulbapedia/Serebii
├── docker-compose.yml        # Showdown server + API + frontend
├── README.md
└── LICENSE                   # MIT
```

## Core Dependencies

- **Pokemon Showdown** (MIT): `git submodule add https://github.com/smogon/pokemon-showdown.git backend/showdown`
- **poke-env** (MIT, `pip install poke-env`): Python wrapper for Showdown's battle protocol. Handles websocket communication, battle state parsing, and bot framework.
- **FastAPI** (`pip install fastapi uvicorn`): API layer between frontend and simulation.
- **React + Vite + TypeScript**: Frontend.
- **Node.js >= 20**: Required by Showdown.
- **Python >= 3.10**: Required by poke-env.

## Phase 1: Simulation Engine (start here)

### 1.1 Local Showdown Server

Set up the Showdown server as a submodule. Configure it to run with `--no-security` for local simulation (no auth, no rate limiting). The server should start automatically when the API starts (or via docker-compose).

### 1.2 NPC Bot (`npc_bot.py`)

Subclass `poke-env`'s `Player`. The NPC bot should mimic in-game AI behavior:

- **Move selection**: Prefer super-effective moves. Among equally effective moves, pick highest base power. Never switches voluntarily (most in-game NPCs don't switch intelligently). Falls back to random if no clear best move.
- **No items**: NPCs in most games don't use items mid-battle (some gym leaders in newer gens do -- handle this later).
- This does NOT need to be a good bot. It needs to be an *accurate simulation of how NPCs actually play*.

### 1.3 Player Bot (`player_bot.py`)

Subclass `poke-env`'s `Player`. The player bot represents "reasonably competent play":

- Use super-effective moves when available.
- Switch when current Pokemon is at a severe type disadvantage and a better option exists.
- Factor in speed: if you can OHKO and you're faster, attack. If you can't and you're slower, consider switching.
- Use status moves when appropriate (e.g., set up if opponent can't threaten you).
- This should play better than the NPC bot but doesn't need to be optimal. "Smart casual" play.

Provide a strategy enum so users can eventually choose between:
- `AGGRESSIVE` (always attack with best move, minimal switching)
- `SMART` (the default above)
- `CONSERVATIVE` (prioritize safe switches, avoid risky plays)

### 1.4 Monte Carlo Runner (`sim_runner.py`)

```python
async def simulate_matchup(
    player_team: list[dict],      # Player's team in Showdown format
    npc_team: list[dict],         # NPC's team in Showdown format
    n_simulations: int = 1000,    # Number of battles to run
    player_strategy: str = "SMART",
    gen: int = 9,                 # Generation for battle mechanics
) -> SimulationResult:
    """
    Returns:
        SimulationResult with:
            - win_rate: float (0.0 to 1.0)
            - confidence_interval_95: tuple[float, float]
            - total_simulations: int
            - avg_remaining_pokemon: float (on wins)
            - avg_remaining_hp_pct: float (on wins)
            - pokemon_usage: dict[str, PokemonStats]  # per-pokemon KO count, faint rate, etc.
    """
```

For **gauntlet mode** (sequence of NPC battles):
- Simulate the full gauntlet as a single run: battle NPC 1, carry HP/PP state forward, battle NPC 2, etc.
- Track where in the gauntlet the player typically fails.
- Return per-battle and cumulative win rates.

### 1.5 NPC Data (`npc_data/`)

JSON files per generation, per NPC trainer. Start with Gen 1 gym leaders as proof of concept. Structure:

```json
{
    "game": "red_blue",
    "generation": 1,
    "trainers": [
        {
            "name": "Brock",
            "location": "Pewter City Gym",
            "type": "gym_leader",
            "badge": "Boulder Badge",
            "team": [
                {
                    "species": "Geodude",
                    "level": 12,
                    "moves": ["Tackle", "Defense Curl"],
                    "ability": null,
                    "item": null,
                    "evs": {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
                    "ivs": {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
                    "nature": null
                },
                {
                    "species": "Onix",
                    "level": 14,
                    "moves": ["Tackle", "Screech", "Bide", "Bind"],
                    "ability": null,
                    "item": null,
                    "evs": {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
                    "ivs": {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
                    "nature": null
                }
            ],
            "ai_behavior": "default"
        }
    ]
}
```

Source data from Bulbapedia's trainer pages. For Gen 1, NPC IVs are 9/8/8/8 (DVs in Gen 1 terms) and there are no EVs, abilities, natures, or held items. Later gens add these. The data format should accommodate all gens even if fields are null for early gens.

Write a scraping script (`scrape_npc_data.py`) that pulls this data, but for the initial prototype, manually define Brock, Misty, and Lt. Surge to unblock development.

## Phase 2: API Layer

### 2.1 FastAPI Endpoints

```
POST /api/simulate
    Body: {
        player_team: [...],        # Showdown export format or structured JSON
        npc_name: "Brock",
        game: "red_blue",
        n_simulations: 1000,
        player_strategy: "SMART"
    }
    Response: SimulationResult (as defined above)

POST /api/simulate/gauntlet
    Body: {
        player_team: [...],
        npcs: ["Brock", "Misty", "Lt. Surge"],
        game: "red_blue",
        n_simulations: 1000,
        player_strategy: "SMART"
    }
    Response: GauntletResult (per-battle + cumulative)

GET /api/npcs?game=red_blue
    Response: List of available NPC trainers for that game

GET /api/games
    Response: List of supported games
```

### 2.2 Team Input Parsing

Accept teams in **Showdown export format** (the de facto standard):

```
Charizard @ Charcoal
Level: 36
EVs: 0 HP / 0 Atk / 0 Def / 0 SpA / 0 SpD / 0 Spe
- Flamethrower
- Slash
- Dragon Rage
- Smokescreen
```

Also accept a simplified JSON format for programmatic use. The parser should validate species names, move names, and levels against Showdown's data files.

## Phase 3: Frontend

### 3.1 Team Input

- Text area accepting Showdown export format (with a "How do I format my team?" helper).
- Alternatively, a form-based builder: pick species from dropdown, set level, pick 4 moves from that species' learnset for the selected game. Auto-populate stats.
- Show the parsed team back to the user for confirmation before simulating.

### 3.2 NPC Selector

- Pick a game (Red/Blue, Gold/Silver, ..., Scarlet/Violet).
- Pick a trainer category (Gym Leaders, Elite Four, Champion, Route Trainers).
- Pick specific trainer(s). For gauntlet mode, select multiple in order.

### 3.3 Results Display

- Big number: **Win Rate: 87.3%** with 95% CI shown.
- Per-Pokemon breakdown: which of your Pokemon contributed most, which fainted most often.
- For gauntlets: a progress bar or waterfall chart showing cumulative survival probability at each stage.
- Option to re-run with more simulations for tighter confidence intervals.

### 3.4 Design Direction

- Clean, data-focused utility aesthetic. Think Smogon's damage calculator or a sports analytics dashboard.
- Dark theme default. Monospace or semi-mono font for stats/numbers.
- No official Pokemon imagery. Use colored type badges (Fire = red pill, Water = blue pill, etc.) for visual distinction.
- Responsive, works on mobile.

## Phase 4: Polish & Expansion (future)

- Add more gens and trainers via the scraping pipeline.
- Nuzlocke mode: if a Pokemon faints, it's gone for the rest of the gauntlet.
- "What level do I need?" mode: binary search on player team level to find the threshold where win rate crosses 50%, 75%, 90%.
- Route planner: model the full route between cities including wild encounters and trainer battles.
- Share results via URL (encode team + NPC in query params).

## Development Notes

- **Start with Phase 1.** Get two bots playing 100 battles on a local Showdown server and printing win rates to stdout. Everything else builds on that.
- **Gen 1 first.** It's the simplest mechanically (no abilities, no items, no natures, no EVs beyond stat exp). Prove the concept, then expand.
- **poke-env handles the hard parts.** Don't reimplement battle mechanics. Let Showdown do all damage calculation, type effectiveness, speed priority, etc.
- **NPC data is the long tail.** The simulation engine is generic; expanding to new games is a data entry problem, not a code problem.
- The Showdown server runs locally. This is not connecting to smogon's public server. For production, the server runs in the same container/host as the API.

## Licensing

- All code in this project: **MIT License**.
- Pokemon Showdown engine: **MIT License** (include their copyright notice).
- poke-env: **MIT License**.
- No official Pokemon assets are included or required.
- Pokemon species names, move names, and type names are factual game data and are not copyrightable (game mechanics are not protected under US copyright law), but the trademark "Pokemon" should be used descriptively, not as branding. Consider a project name that doesn't include "Pokemon" in it (e.g., "Trainer Odds", "Gym Check", "Route Calc").