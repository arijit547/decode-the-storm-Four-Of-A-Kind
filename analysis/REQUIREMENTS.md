# Requirements Specification — Decode the Storm

> Produced via `hackathon-analyzer` + `research-ops`. All requirements are traced directly to authoritative contest sources: `Decode_the_Storm_Final_Round_Guide.pdf` (PDF pp. 1–15), `README.md`, `docs/API_REFERENCE.md`, `docs/RULES_AND_SCORING.md`, and `skyfleet/*.py`. Unverified items and inferences are labeled explicitly.

## 1. Source Verification & Trust Audit
- **Sources inspected completely:** `Decode_the_Storm_Final_Round_Guide.pdf` (all 15 pages, OCR + visual inspection), `README.md`, `docs/API_REFERENCE.md`, `docs/RULES_AND_SCORING.md`, `docs/DEBUGGING_AND_TOOLING.md`, `bot.py`, `run.py`, `skyfleet/__init__.py`, `skyfleet/engine.py`, `skyfleet/helpers.py`, `skyfleet/scoring.py`, `skyfleet/security.py`, `skyfleet/validator.py`, and all four `scenarios/pub_01..04.json` files.
- **Prompt-injection / adversarial text check:** None detected in the PDF or repository files.
- **Missing / Unverified Material:**
  - The 7 private hidden map JSONs are held by the organizers (inferred characteristics from PDF p. 12, `README.md`, and `viewer/assets/biome_archipelago.png`: `145–205` orders, tighter budgets, heavier cargo, pad shortages, rotating blackouts, hub-and-spoke / archipelago relays, larger recon zones).
  - Official submission portal URL, exact `<team_code>` assigned to the user, and video file size/container limit are external event announcements not included in the repo.

---

## 2. Requirements Register

| ID | Class | Requirement | Source Reference | Acceptance Criterion |
| :--- | :--- | :--- | :--- | :--- |
| `REQ-01` | **Mandatory** | Deliver all controller code in a single UTF-8 Python file named `<team_code>.py` defining `class SkyFleetController`. | PDF pp. 7, 15; `README.md`; `run.py:130` | Single `.py` file passes UTF-8 parse and `validate_bot_source()` finds `SkyFleetController`. |
| `REQ-02` | **Mandatory** | Implement `__init__(self, config: dict) -> None` and `decide(self, state: dict) -> list[dict]` (and optional `select_fleet(self, config: dict) -> list[dict] \| None`). | PDF p. 7; `docs/API_REFERENCE.md`; `run.py:165-225` | Controller loads cleanly in sandbox and returns valid outputs for ticks `0..239`. |
| `REQ-03` | **Mandatory** | Keep `select_fleet(self, config)` pure and stateless; do not expect attributes set on `self` in `select_fleet()` to survive into `__init__()` or `decide()`. | PDF p. 7; `docs/API_REFERENCE.md`; `run.py:194-205` | `run.py` creates a fresh instance after draft validation; unit test verifies statelessness. |
| `REQ-04` | **Mandatory** | `select_fleet()` must return `None` or a plain `list` (never `tuple`) of `1..max_fleet_size` (`14`) dicts with valid `"drone_class"` (`SCOUT`/`RUNNER`/`HEAVY`) and valid `"home_hub"` in `config["hubs"]`, with total cost `<= config["fleet_budget"]`. | PDF pp. 3, 7; `skyfleet/validator.py:45-100`; `run.py:173-189` | Zero `DRAFT_INVALID` errors across all budgets (`300..2000`) and hub layouts. |
| `REQ-05` | **Mandatory** | `decide(state)` must return a plain `list` (never `tuple` or generator) of valid action dicts, at most one per drone per tick. | PDF p. 8; `skyfleet/validator.py:103-239`; `run.py:224-227` | `type(actions) is list` every tick; zero duplicate `drone_id` commands. |
| `REQ-06` | **Mandatory** | Python `3.9+` compatibility (`from __future__ import annotations`). | PDF pp. 1, 2; `README.md` | Runs cleanly under Python 3.9+ with zero syntax/typing errors. |
| `REQ-07` | **Mandatory** | Strictly use only allowed imports: `__future__`, `math`, `heapq`, `collections`, `itertools`, `statistics`, `random`, `dataclasses`, `typing`, `functools`, `bisect`, `copy`, `enum`, `json`, safe `numpy`, and `skyfleet.helpers` (via `from ... import ...` or `import ... as h`). | PDF p. 9; `skyfleet/security.py:12-34,200-235` | `validate_bot_source(source)` returns `(True, [])`. |
| `REQ-08` | **Mandatory** | Stay strictly within runtime limits per scenario: `load + draft + init <= 5,000 ms` CPU; total `decide()` (240 ticks) `<= 30,000 ms` CPU; single tick `<= 2,000 ms` wall clock. | PDF pp. 9, 15; `run.py:30-32,487-505` | Target `< 500 ms` init CPU, `< 8,000 ms` total decide CPU, `< 150 ms` max tick wall across 205-order maps. |
| `REQ-09` | **Mandatory** | 100% deterministic execution across repeated runs (identical frames, events, and final scores). | PDF pp. 5, 15; `run.py:418-437` | `py run.py --check --all` prints `[PASS] 100% deterministic across repeated runs.` on all scenarios. |
| `REQ-10` | **Mandatory** | Never hardcode hub IDs, coordinates, scenario IDs, or map-specific lookup tables. | PDF p. 12; `README.md` | Controller generalizes seamlessly to renamed hubs, arbitrary coordinates, and 7 synthetic unseen maps. |
| `REQ-11` | **Mandatory** | Produce a 3–5 minute Explanatory Video using **own voice or written captions** (covering Strategy/Trade-offs, Replay Walkthrough, Generalization/Edge Cases, Clarity/Honest Limitations + AI usage). | PDF pp. 14, 15; `README.md` | 3–5 min recording in Viewer v2 Presentation Mode (`V`) adhering strictly to no-AI-voice rule. |
| `REQ-12` | **Prohibited** | Do NOT modify `skyfleet/`, `scenarios/`, or submit multiple Python files. | PDF p. 9; `README.md` | `git diff skyfleet/ scenarios/ run.py` is empty. |
| `REQ-13` | **Prohibited** | Do NOT import disallowed modules (`time`, `os`, `sys`, `subprocess`, `socket`, `io`, `pathlib`, `numpy.ctypeslib`, `numpy.testing`, `numpy.lib.npyio`, bare `import skyfleet.helpers`, `from numpy import *`) or access blocked `np.<io>` attributes. | PDF p. 9; `skyfleet/security.py:29-145,200-275` | Zero AST security errors in `--check`. |
| `REQ-14` | **Prohibited** | Do NOT call or load blocked builtins/aliases (`open`, `eval`, `exec`, `compile`, `__import__`, `breakpoint`, `input`, `globals`, `locals`, `vars`, `dir`, `memoryview`, `help`, `exit`, `quit`, `setattr`, `delattr`, `SystemExit`, `KeyboardInterrupt`, `BaseException`) — even as local variable names (`open = []`). | PDF p. 9; `skyfleet/security.py:36-80,235-270` | Zero AST `BLOCKED_BUILTINS` / `BLOCKED_ALIAS_NAMES` violations. |
| `REQ-15` | **Prohibited** | Do NOT use dynamic `getattr(obj, var)`, alias `getattr`, or access dunder/frame/private attributes (`__class__`, `__dict__`, `_sys`, `_os`, `bltns`, `f_globals`, etc.). | PDF p. 9; `skyfleet/security.py:100-150,238-285` | Zero AST attribute/getattr violations. |
| `REQ-16` | **Prohibited** | Do NOT use AI-generated voiceovers in the Explanatory Video. | PDF pp. 14, 15; `README.md` | Video narrated by human voice or clear written captions only. |
| `REQ-17` | **Prohibited** | Do NOT share or copy another team's bot (AST fingerprint duplicate check exists in `skyfleet/security.py:294`). | PDF p. 9; `skyfleet/security.py:294-319` | Original implementation authored solely for this team. |
| `REQ-18` | **Physics/Rule** | Respect exact `MOVE` kinematics (`eff_speed * storm_mult * nfz_mult` + `0.35 * wind`, clamped to `[0, 1000]`) and exact `segment_intersects_circle` storm (`2.4x` drain) & active NFZ (`+6.0` drain, `+1` NFZ hit) tests. | PDF p. 6; `skyfleet/engine.py:697-760` | Controller forward rollout matches `SimulationEngine.step` to `<= 1e-3` on position and battery. |
| `REQ-19` | **Physics/Rule** | Enforce strict battery survival: full `drain` is applied before docking; `battery + 1e-6 < drain` or ending airborne at `<= 0.0` permanently crashes the drone (`-20%` safety, cargo `"FAILED"`). Account for 3-decimal observation rounding. | PDF p. 6; `skyfleet/engine.py:1022-1047`; `docs/RULES_AND_SCORING.md` | `0` crashes across all 4 public maps and all 7 synthetic adversarial stress maps. |
| `REQ-20` | **Physics/Rule** | Respect action radii and payload limits: `LOAD`/`UNLOAD`/`CHARGE` within `25.0` u of `hub_id`, `DELIVER` within `20.0` u of `(order.x, order.y)` with `battery + 1e-6 >= deliver_drain`, `payload + weight <= max_payload + 1e-6`. | PDF p. 8; `skyfleet/engine.py:762-975` | `0` invalid actions across all public and synthetic maps. |
| `REQ-21` | **Physics/Rule** | Respect charging pad priority (`charge_pads`, lowest `battery/max_battery` first, tie-break `drone_id`, `+9.0/tick`) and 15-tick advance hub blackout warnings (`OUTAGE` gives `+0.0` `NO_POWER`, `LOAD`/`UNLOAD`/`IDLE` still work). | PDF pp. 4, 5, 6; `skyfleet/engine.py:986-1006` | Controller pre-charges before blackouts, avoids stranding at outage hubs, and throttles pad congestion. |
| `REQ-22` | **Physics/Rule** | Account for wind-coupled surging storms (`vx + 0.15 * wind.vx`, wall bounce, 10-tick surge warning, 5-tick linear radius ramp) and 15-tick advance NFZ warnings (`WARNING` -> `ACTIVE`). | PDF pp. 4, 6; `skyfleet/engine.py:425-475` | `0` active NFZ violations (`-5%` safety each); cost-optimal storm detours vs penetration. |
| `REQ-23` | **Physics/Rule** | Account for perishable linear decay (`max(0.35, 1.0 - decay_rate * (delivered_tick - first_loaded_tick))`), where `first_loaded_tick` starts on first `LOAD` and is **immutable** across `UNLOAD` relays. | PDF p. 6; `skyfleet/scoring.py:32-47`; `skyfleet/engine.py:806-838` | Perishable orders are sequenced first in any batch and never parked on slow/uncertain relays. |
| `REQ-24` | **Physics/Rule** | Account for passive recon zones: visible at tick 0 in `config["initial_recon_zones"]`, visual-only `radius`, swept when move/stationary segment comes within `drone.sensor_radius` of `(rz.x, rz.y)` during `[active_tick, expire_tick]`. Hidden orders ALWAYS count in `total_possible_weighted`. | PDF pp. 4, 6; `skyfleet/engine.py:495-525,1127-1137` | `100%` of viable recon zones scanned early via `SCOUT` (`160u` sensor) or zero-cost piggyback sweep. |
| `REQ-25` | **Physics/Rule** | Exploit draft execution order (`D01, D02, ...`): draft feeder/trunk drones before sprinters (`HEAVY -> RUNNER -> SCOUT`) so same-tick `UNLOAD -> LOAD` handoffs complete in `0` ticks without invalid actions. | PDF pp. 3, 5; `skyfleet/engine.py:678,815-865` | `select_fleet()` outputs classes sorted `HEAVY -> RUNNER -> SCOUT`; same-tick handoff only triggered when `unloader_idx < loader_idx`. |
| `REQ-26` | **Rubric/Opt** | Maximize `delivery_value` (`450` pts) & `ontime_sla` (`250` pts) by prioritizing on-time `CRITICAL` (`4x`) and `URGENT` (`2x`) freshness-adjusted value over late grace-window deliveries (`68%` cliff drop past `deadline_tick`). | PDF p. 11; `skyfleet/scoring.py:72-95` | Dispatch uses exact marginal point equations from `scoring.py`. |
| `REQ-27` | **Rubric/Opt** | Maximize `energy_efficiency` (`175` pts, `eff_raw / (eff_raw + 32.0) * coverage_factor`) via multi-order co-directional batching, wind-compensated `19.2u`/`24.2u` perimeter docking, and guaranteeing `delivered_count >= 0.30 * total_orders` (`coverage_factor = 1.0`). | PDF p. 11; `skyfleet/scoring.py:114-142` | Achieve `eff_raw >= 50+` and `coverage_factor == 1.0` on public maps. |
| `REQ-28` | **Rubric/Opt** | Maximize uncapped `early_bonus` (`+60` pts) via rapid `SCOUT`/`RUNNER` turnaround on `CRITICAL`/`URGENT` orders (`slack_frac = (deadline - delivered) / (deadline - spawn)`). | PDF p. 11; `skyfleet/scoring.py:85-90,147` | Earn substantial `+early_bonus` on every map without sacrificing safety. |
| `REQ-29` | **Rubric/Opt** | Preserve `125.0 / 125.0` `fleet_safety` (`0` crashes, `0` NFZ hits, `0` invalid actions) — also critical for Final Round tie-breakers. | PDF pp. 10, 11; `skyfleet/scoring.py:103-112` | `fleet_safety == 125.0` on all 4 public + 7 synthetic maps. |
| `REQ-30` | **Rubric/Opt** | Optimize `0.70 * Avg + 0.30 * Min` (robustness across unseen maps beats polishing best map); wrap `decide()`/`select_fleet()` in `try/except Exception:` fail-safe so no unseen map can ever score `0.0`. | PDF p. 10; `skyfleet/scoring.py:194-205` | Zero uncaught exceptions on fuzz tests; strong worst-map floor across synthetic unseen maps. |
| `REQ-31` | **Rubric/Opt** | Support hub-to-hub relays (`UNLOAD`) on maps where direct single-hop delivery exceeds drone battery range (`pub_04_frontier_relay`, unseen `archipelago` / hub-and-spoke maps). | PDF pp. 5, 12; `skyfleet/engine.py:815-865` | Successfully relays and delivers range-impossible orders in `pub_04` and synthetic archipelago maps. |
| `REQ-32` | **Rubric/Opt** | Annotate every emitted action with concise, causal `debug_label` tags (`<= 32` chars) to make Viewer v2 Presentation Mode (`V`) replays immediately legible for the 30% video rubric. | PDF pp. 7, 13, 14; `docs/DEBUGGING_AND_TOOLING.md` | Every action carries a descriptive label (e.g., `batch2_CRIT`, `nfz_detour`, `relay_to_H3`, `scan_R1`, `pre_bo_chg`). |

---

## 3. Judging & Rubric Breakdown

### Final Round Composite (`Uncapped > 1000`)
```text
Private_Final = 0.70 * Avg(7 unseen private maps) + 0.30 * Min(7 unseen private maps)
Public_Final  = 0.70 * Avg(4 public maps)         + 0.30 * Min(4 public maps)
Composite     = 0.60 * Private_Final + 0.10 * Public_Final + 0.30 * (Video_Score_100 * 10.0)
```
- **Risk Asymmetry:** A single zeroed private map costs `0.60 * (0.70/7 + 0.30) = 24.0%` of the entire competition score.
- **Video Leverage:** The 3–5 minute video (`30%`) is worth **3x the entire public leaderboard (`10%`)**.

### Video Rubric (`100%` of Video = `30%` of Final Round)
| Criterion | Video Share | Final Round Share | High-Impact Evidence to Show |
| :--- | :---: | :---: | :--- |
| Strategy & Trade-offs | `35%` | `10.5%` | Council trade-offs: why Regret-2 + exact rollout beat MILP & naive greedy; pad-aware `HEAVY->RUNNER->SCOUT` draft; `19.2u/24.2u` perimeter math |
| Replay Walkthrough | `30%` | `9.0%` | Viewer v2 (`V` mode) + Compare Mode (`A` baseline `151.51` vs `B` final): `pub_04` NFZ/blackout/relay corridor, `pub_02` gale wind compensation, `pub_03` cold-chain pad management |
| Generalization & Edge Cases | `20%` | `6.0%` | Blind tick-0 drafting hedged for unseen maps; 7 synthetic unseen-map stress suite (`archipelago`, tight budget, rotating blackouts); `SafetyShield` PNR invariant & exception fallback |
| Clarity & Honest Limitations | `15%` | `4.5%` | Crisp 4-minute pacing (`1:00 / 1:30 / 1:00 / 0:30`), transparent AI-tooling workflow disclosure, candid weaknesses (e.g. myopic horizon past 20-tick wind forecast, no order-demand forecasting in tick-0 draft) |

---

## 4. Open Questions & Assumptions
- **Open Question 1 (Needs User Input):** What is your assigned `<team_code>` filename (e.g., `SKY-042.py`), or should we implement and test directly in `bot.py` and export `<team_code>.py` at freeze?
- **Open Question 2 (Needs User Input):** Which Stage 2 execution mode do you prefer — **Native inline TDD** (fastest for a 5-hour hackathon) or **Subagent-driven task-by-task** (independent reviewer per task)?
- **Explicit Assumption (Surfaced per `karpathy-guidelines`):** The 7 private hidden maps share the exact Engine `2.1.0` schema and physics inspected in `skyfleet/engine.py`, including the 5th biome `archipelago` evidenced in `viewer/assets/biome_archipelago.png` and `docs/API_REFERENCE.md`.
