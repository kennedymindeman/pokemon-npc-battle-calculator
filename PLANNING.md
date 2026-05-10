# Implementation Planning

## Spec Gaps & Resolutions

### 1. Gen 1 DV Values (RESOLVED)

The example JSON originally showed all IVs as `0`. The correct values for NPC trainer Pokemon in Gen 1 are:

```json
"ivs": {"hp": 8, "atk": 9, "def": 8, "spa": 8, "spd": 8, "spe": 8}
```

**Why:** In Gen 1, trainer Pokemon have DVs (0–15) of Atk=9, Def=8, Spc=8, Spe=8. HP DV is derived:
`(Atk%2)*8 + (Def%2)*4 + (Spe%2)*2 + (Spc%2) = 8`.

**Note on `spa`/`spd`:** Gen 1 has a single "Special" stat, not SpA/SpD. Showdown's Gen 1 format treats both `spa` and `spd` as Special — setting them both to 8 is correct and consistent.

The example JSON in SPEC.md has been updated.

---

### 2. Gauntlet HP/PP Carry — Options

The problem: Showdown always initializes Pokemon at full HP/PP. To simulate a gauntlet where damage carries forward, we need to reconstruct degraded teams between fights.

#### Option A: poke-env state extraction + team reconstruction (Recommended)

After each battle, read the `Battle` object's per-Pokemon HP% and per-move PP remaining from poke-env. For the next battle, construct a Showdown team export where:
- HP is approximated by adjusting the Pokemon's `maxhp` via EV/IV/level manipulation to make full HP equal the remaining HP value.
- PP is set via the `ppup` field and move ordering (can't set exact PP, only remaining PP via tracking turns used).

**Pro:** No Showdown modification required, uses existing poke-env APIs.
**Con:** HP is an approximation (exact HP is a stat, you can only set max HP), PP can drift slightly. Acceptable for Monte Carlo purposes since we're averaging over many runs.

**Implementation note:** poke-env's `Pokemon` object exposes `current_hp_fraction` and per-move `current_pp` after each turn. Capture the final state with an `on_battle_end` hook.

#### Option B: Showdown `|sethp|` protocol injection

Between battles, connect to the local Showdown server and send `|sethp|` and `/pp` commands to manually set Pokemon state before the next fight starts.

**Pro:** Exact HP/PP values.
**Con:** Requires low-level Showdown protocol hacking; `sethp` is a display-only command in standard Showdown, not a state mutation — would need server-side changes.

#### Option C: Custom mid-weight battle loop

Skip poke-env for gauntlets. Write a state machine that:
1. Runs each fight via poke-env normally.
2. After each fight, records the exact end state (HP fractions, PP remaining).
3. Passes a modified team spec into the next fight, using Option A's approximation.

**Pro:** Clean separation of gauntlet logic from single-fight logic.
**Con:** More code, but it's well-isolated. Likely the right architecture for a v2 gauntlet.

#### Option D: Sequential re-simulation with HP/PP as simulation parameters

Instead of carrying literal state, model HP/PP carry statistically: run N single-fight simulations and record the distribution of exit states (HP%, fainted Pokemon). Use that distribution to parameterize the starting state for the next fight.

**Pro:** No state plumbing at all, fully parallelizable.
**Con:** Loses correlation between runs (a player who barely survives fight 1 should have low HP entering fight 2 — this averages that away). Less accurate for tight matchups.

**Recommendation:** Start with Option A for the prototype. If accuracy requirements grow, move to Option C.

---

### 3. Gen 1 NPC AI — Research Findings

The spec describes NPC move selection as "prefer super-effective, then highest base power." The actual Gen 1 AI is more nuanced:

#### How it works

Each move starts at priority **10**. Lower priority = more likely to be selected (rejection sampling). The AI has three possible **modifications**, each reducing or increasing a move's priority:

| Modification | Effect | Priority delta |
|---|---|---|
| 1 — Status restriction | If opponent already has a status condition, disfavor moves whose *only* effect is inflicting a status | +5 (less likely) |
| 2 — Second-turn preference | On the 2nd turn the Pokemon is out, favor specific move effects (binding, stat-raising, etc.) | -1 (more likely) |
| 3 — Type effectiveness | Favor super-effective moves; disfavor not-very-effective moves | -1 / +1 |

The base random selection uses move slots with weights ~**63:64:63:66** before modifications are applied, so there is always some inherent randomness.

#### Trainer class AI levels

Which modifications apply depends on **trainer class**, not individual trainer:

- **Gym Leaders, Elite Four, Champion:** All three modifications (highest AI).
- **Most named trainers (Rival, etc.):** Typically modifications 1 + 3.
- **Route trainers (Youngster, Bug Catcher, etc.):** Often only modification 3, or none.

This means a Youngster's AI is nearly random, while Brock's is type-aware with status and second-turn logic.

#### Implications for `npc_bot.py`

The spec's current description is a reasonable first approximation for gym leaders (since mod 3 covers type preference), but misses:
- The **randomness** even among favored moves (not deterministic).
- The **second-turn behavior** (mod 2) — the AI actively tries binding/setup moves on turn 2.
- The **trainer-class distinction** — route trainers shouldn't use the same AI as gym leaders.

**Recommendation:** Add a `ai_level` field to the NPC data JSON (values: `"random"`, `"basic"`, `"smart"`) and implement the three modifications as toggleable flags in `npc_bot.py`. Map trainer classes to levels in the data.

Update to the `ai_behavior` field in NPC JSON:
```json
"ai_behavior": {
    "level": "smart",
    "modifications": [1, 2, 3]
}
```

---

### 4. Concurrency Model for Monte Carlo — Options

1000 sequential battles at ~1–2s each = 17–33 minutes. Not acceptable.

#### Option A: asyncio concurrent battles via poke-env (Recommended for v1)

poke-env natively supports concurrent battles on a single Showdown server via asyncio. Set `max_concurrent_battles` on the `Player` instance.

```python
player = PlayerBot(max_concurrent_battles=50)
npc = NpcBot(max_concurrent_battles=50)
await asyncio.gather(*[run_battle(player, npc) for _ in range(1000)])
```

At 50 concurrent battles × ~2s per battle: **~40 seconds for 1000 battles.**

**Pro:** Minimal infrastructure, native to poke-env, single Showdown process.
**Con:** One Showdown server is the bottleneck; untested at exactly what concurrency limit it saturates. Tune empirically.

#### Option B: Multiple Showdown server instances

Spin up N Showdown processes on sequential ports (8000, 8001, ...), distribute battles across them. Use a worker pool where each worker owns one server.

**Pro:** Scales to arbitrary throughput.
**Con:** Adds orchestration complexity, Docker port mapping, process lifecycle management. Probably unnecessary for 1000 battles.

#### Option C: ProcessPoolExecutor, one server per process

Fork N Python processes, each starts its own Showdown server and poke-env client, runs K=1000/N battles, reports results back.

**Pro:** True parallelism, bypasses GIL entirely.
**Con:** Showdown startup time (~2–3s) per worker; high memory per process; complex result aggregation.

#### Option D: Sequential with streaming progress

Run 1000 battles sequentially, stream progress (current battle count, running win rate) to the frontend via Server-Sent Events. Return early once confidence interval is tight enough.

**Pro:** Simplest implementation, no concurrency bugs, CI-based early stopping is statistically sound.
**Con:** Slow wall time; bad UX for impatient users.

**Recommendation:** Option A for v1. Add early-stopping (stop when 95% CI width < 0.05) to reduce average simulations needed from 1000 to ~300–400 for non-close matchups.

---

## Build Order

1. **Scaffold** — project structure, Showdown submodule, `requirements.txt`
2. **Smoke test** — two poke-env bots fight one battle on local Showdown, print result to stdout
3. **`npc_bot.py`** — Gen 1 AI with modification flags
4. **`player_bot.py`** — SMART strategy
5. **Brock + Misty + Lt. Surge data** — manual JSON, correct Gen 1 DVs
6. **`sim_runner.py`** — async runner, Option A concurrency, early stopping
7. **`api.py`** — FastAPI wrapper around sim_runner
8. **Frontend scaffold** — Vite + React, wire up to API
9. **Gauntlet mode** — Option A HP/PP carry
10. **Scraping pipeline** — expand NPC data

---

---

## Phase 4 Feature: Pokemon Recommendations

"Given where you are in the game, what Pokemon should you catch/train for the next gym?"

### Data requirements (new, not yet planned)

- **Route availability data**: which Pokemon appear on which routes, at what levels, before each gym. Exists on Bulbapedia; would be a natural extension of `scrape_npc_data.py`. Needs a new data layer: `npc_data/gen4/routes_bdsp.json` mapping gym → [available routes] → [Pokemon, min_level, max_level].
- **Learnsets at level**: what moves does a Pokemon actually have at its catchable level? poke-env/Showdown already has this data — it's what `team_builder.py` will use anyway.

### Recommendation algorithm

Use the simulator itself as the ranking engine rather than heuristics or scraped guides:

1. For each Pokemon available before the target gym (from route data), construct a level-appropriate team with its best learnset moves at that level.
2. Run N simulations against the NPC's team.
3. Rank by win rate.

This is more principled than any static heuristic and reuses the engine you're already building.

**Bonus scoring on top of sim win rate** (things the simulator doesn't capture):

| Signal | Heuristic |
|---|---|
| Evolution proximity | +bonus if Pokemon evolves within 5 levels — base stats understate its near-future power |
| Multi-gym coverage | Score win rate against the *next two* gyms too; reward Pokemon that stay relevant |
| Availability level | Penalize Pokemon catchable at a high level relative to the gym (less training time) |

### Why not scrape human guides

Human guides capture genuine judgment (e.g., "Budew is bad before Roark because it doesn't learn anything useful until much later") but encode it as prose. Parsing that into structured data is fragile and inconsistent across sources. The three heuristics above cover the same ground reliably.

---

## Obedience Cap

In BDSP, traded Pokémon above a level threshold won't obey without the required badge. Own-caught Pokémon are unaffected.

| Badges held | Max obedient level (traded) |
|---|---|
| 0 | 10 |
| 1 (Coal — Roark) | 20 |
| 2 (Forest — Gardenia) | 30 |
| 3 (Cobble — Maylene) | 40 |

**Current simulator state:** Showdown has no obedience mechanic; all Pokémon obey 100% of the time. This is accurate for Pokémon the player caught themselves. For traded Pokémon above the cap, the simulator overestimates win rate.

**TODO:** Accept an optional `badges` parameter in `simulate_matchup` / `find_win_level`. When the recommended level exceeds the obedience cap for the given badge count, return a warning in the result. Full disobedience simulation (random moves, self-hits, skipped turns) is a lower-priority enhancement.

---

## Open Questions

- What concurrency level saturates the local Showdown server? (Need to benchmark.)
- For gauntlet carry: is HP approximation via stat manipulation acceptable, or do we need exact HP?
