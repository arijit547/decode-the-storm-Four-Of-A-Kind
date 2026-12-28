# Onboarding Guide: Decode the Storm

## Overview
*Decode the Storm* (Decode December · Final Round, Engine `2.1.0`) is a deterministic 240-tick online drone-fleet logistics challenge on a `1000 x 1000` disaster map. Teams submit one sandboxed Python controller (`SkyFleetController`) that drafts a heterogeneous fleet at tick 0 and issues per-tick dispatch commands across unseen, over-subscribed disaster maps (`145–205` orders), paired with a 3–5 minute explanatory video (`30%` of Final Round score).

## Tech Stack
| Layer | Technology | Version / Constraints |
| :--- | :--- | :--- |
| Language | Python | `3.9+` (`from __future__ import annotations`) |
| Numeric Lib | NumPy | Optional, pre-installed (IO/ctypes/testing blocked) |
| Engine | `skyfleet` | Pure-Python deterministic Engine `2.1.0` |
| CLI & Sandbox | `run.py` + `skyfleet/security.py` | AST inspection, restricted builtins, CPU/wall timing, 2x determinism |
| Visualization | `viewer/index.html` | Offline HTML5 canvas Viewer v2 (Presentation Mode `V`, Compare Mode) |
| Testing | `pytest` (local dev only) | Unit + synthetic 7-map adversarial suite (not imported by bot) |

## Architecture & Execution Lifecycle

```text
run.py
  ├── validate_bot_source(source)            # AST allowlist + blocked alias/attr check
  ├── _load_controller_class(sandboxed=True) # Restricted builtins execution
  ├── Pre-init draft pass:
  │     draft_ctrl = SkyFleetController(default_config)
  │     raw_draft  = draft_ctrl.select_fleet(default_config)  # MUST be stateless!
  │     validate_fleet_draft(raw_draft, budget, max_fleet_size, hub_ids)
  ├── Final simulation pass:
  │     engine = SimulationEngine(scenario, fleet_draft=validated_draft)
  │     controller = SkyFleetController(engine.get_init_config())  # Fresh instance!
  └── For tick in 0..239:
        obs = engine.get_observation()
        raw_actions = controller.decide(obs)  # Plain list[dict] ONLY
        engine.step(raw_actions)
```

### Tick Execution Order (`skyfleet/engine.py:SimulationEngine.step`)
1. **Validate Actions (`validate_tick_actions`):** At most one valid action per drone; non-`list` return is a fatal `0.0` scenario error. Invalid actions increment `invalid_actions` (`-0.4%` safety each).
2. **Execute Actions in Draft Order (`D01, D02, ...`):** Crashed drones skip. Because execution is sequential by draft index, an earlier drone executing `UNLOAD` and a later drone executing `LOAD` at the same hub completes a **0-tick same-tick relay handoff**; reversing the order fails `LOAD`.
3. **Resolve Charging Pads:** Hubs in `"OUTAGE"` grant `+0.0` (`NO_POWER`, not invalid). Powered hubs sort `CHARGE` requesters by `(battery / max_battery, drone_id)` and grant `+9.0` battery to the top `charge_pads` drones; overflow enters `WAITING_PAD` (`0` gain, `0` drain).
4. **Record Replay Frame:** Snapshot positions, scores, hazards, and `debug_label` tags for Viewer v2.
5. **Advance World:** Increment `tick += 1`, apply `wind_schedule`, drift storms by `(vx + 0.15 * wind.vx, vy + 0.15 * wind.vy)` with wall reflections on `[0, 1000]`, ramp storm surges (`5`-tick ramp up/down), emit blackout events, spawn orders with `spawn_tick <= tick`, and expire orders past `expire_tick` (removing them from cargo).

## Key Entry Points
- **`bot.py`** — Starter naive greedy controller (`151.51` public aggregate; crashes `8–10` drones per map).
- **`run.py`** — Local evaluation runner (`--all`, `--scenario`, `--bot`, `--check`, `--view`, `--save-replay`, `--no-snapshots`).
- **`skyfleet/engine.py`** — Authoritative physics, wind/storm/NFZ/blackout/recon simulation, strict battery crash checks.
- **`skyfleet/scoring.py`** — Exact `1000 + 60` uncapped per-scenario scorer and `0.70 * Avg + 0.30 * Min` aggregator.
- **`skyfleet/helpers.py`** — Allowed constants (`DRONE_SPECS`, drain coefficients) and geometric helpers (`segment_intersects_circle`, `intersects_storm`, `intersects_nfz`, etc.).
- **`skyfleet/security.py`** — Exact AST sandbox checker (`ALLOWED_MODULES`, `BLOCKED_ALIAS_NAMES`, `BLOCKED_DUNDER_ATTRS`).
- **`skyfleet/validator.py`** — Draft and per-tick action validation rules.
- **`scenarios/pub_01..04.json`** — The 4 public maps (`valley`, `coastal_gale`, `urban_night`, `mountain_frontier`; note `viewer/assets/biome_archipelago.png` confirms a 5th unseen biome in the 7 private maps).

## Directory Map
```text
.
├── bot.py                        # Starter baseline controller
├── run.py                        # CLI evaluator, AST/determinism checker, Viewer v2 server
├── CLAUDE.md                     # Concise agent rules (<100 lines)
├── Decode_the_Storm_Final_Round_Guide.pdf
├── docs/                         # Official API, Rules/Scoring, Debugging guides
│   └── superpowers/plans/        # Bite-sized TDD implementation plan
├── skyfleet/                     # Immutable simulation engine, scorer, security, validator
├── scenarios/                    # 4 public scenario JSONs (10% weight)
├── viewer/                       # Viewer v2 HTML5 replay app + biome/sprite assets
└── analysis/                     # Multi-skill hackathon analysis, architecture, traceability
```

## Baseline Telemetry (Verified Locally on Commit `b1cb0b7`)
| Scenario | Score | Val / 450 | SLA / 250 | Eff / 175 | Safe / 125 | Early / +60 | Delivered | Crashes | Recon |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | :---: | :---: | :---: |
| `pub_01_valley_ops` | `200.95` | `99.0` | `49.8` | `48.5` | `0.0` | `+3.7` | `28/145` | `9` | `0/0` |
| `pub_02_gale_corridor` | `176.90` | `89.2` | `43.4` | `40.5` | `0.0` | `+3.8` | `26/155` | `8` | `1/1` |
| `pub_03_cold_chain_surge` | `215.88` | `102.5` | `42.6` | `65.8` | `0.0` | `+5.0` | `38/160` | `9` | `1/1` |
| `pub_04_frontier_relay` | `100.22` | `52.1` | `22.3` | `25.2` | `0.0` | `+0.6` | `15/145` | `10` | `1/1` |
| **Aggregate (`0.7*Avg + 0.3*Min`)** | **`151.51`** | — | — | — | — | — | — | **`36`** | **`3/3`** |

## Common Tasks
- **Run all 4 public maps:** `py run.py --all --no-snapshots`
- **Full pre-submission audit:** `py run.py --bot <team_code>.py --check --all`
- **Launch Viewer v2:** `py run.py --bot <team_code>.py --scenario pub_04_frontier_relay --view` (press `V` for Video Presentation Mode, `L` for labels, `F` to follow drone)
- **Compare two bots (`A` vs `B`):** Save two replays via `--save-replay viewer/v1.json` and `--save-replay viewer/v2.json`, open Viewer v2 -> `...` -> **Compare runs**.

## Conventions & Notes
- Git history has only 2 initial commits (`093a17f`, `b1cb0b7`) from the organizer release kit; use Conventional Commits (`feat:`, `fix:`, `test:`, `docs:`) for local iteration branches.
- Always treat `skyfleet/` and `scenarios/` as read-only reference truth.
