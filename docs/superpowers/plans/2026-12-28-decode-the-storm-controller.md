# Decode the Storm Controller Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `superpowers:subagent-driven-development` (recommended) or `superpowers:executing-plans` to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a deterministic, sandbox-compliant, zero-crash single-file `SkyFleetController` (`<team_code>.py`, built in `bot.py` and exported cleanly) that maximizes the Final Round composite (`60%` 7 unseen private maps + `10%` 4 public maps under `0.70*Avg + 0.30*Min`, plus legible Viewer v2 replays for the `30%` explanatory video).

**Architecture:** Scoped Deterministic Architecture B structured as six clean internal sections inside one Python 3.9+ file: `TopologyFleetDrafter` (pad-capped, `HEAVY -> RUNNER -> SCOUT` order), `WorldPredictor` (wind forecast + wind-coupled surging storm reflection + NFZ/blackout timelines), `HazardRouter` (wind-compensated `19.2u/24.2u` perimeter aiming + tangent NFZ/storm detours), `CandidateGenerator` (1–2 stop perishable-first bundles, recon sweeps, stateless monotone relays), `Regret2Dispatcher` (exact `scoring.py` marginal points per effective drone-tick + pad-aware blackout charging), and `SafetyShield` + `PreValidator` (1-step Point-of-No-Return override + `try/except Exception` fail-safe).

**Tech Stack:** Python `3.9+` (`from __future__ import annotations`), stdlib (`math`, `heapq`, `collections`, `itertools`, `dataclasses`, `typing`, `random`), `skyfleet.helpers` (allowed), `pytest` (local tests only — never imported in the controller).

**Spec:** `analysis/ARCHITECTURE.md` (supported by `analysis/REQUIREMENTS.md` and `analysis/EDGE_CASES.md`).

## Global Constraints

- Single UTF-8 `.py` controller file defining `class SkyFleetController` (`select_fleet`, `__init__`, `decide`); NEVER modify `skyfleet/`, `scenarios/`, or `run.py`.
- `select_fleet(self, config)` MUST be pure/stateless and return `None` or a plain `list[dict]` (`1 <= len <= max_fleet_size`, `sum(cost) <= fleet_budget`); `decide(self, state)` MUST return a plain `list[dict]` (never `tuple`).
- Allowed imports ONLY: `__future__`, `math`, `heapq`, `collections`, `itertools`, `statistics`, `random`, `dataclasses`, `typing`, `functools`, `bisect`, `copy`, `enum`, `json`, safe `numpy`, and `from skyfleet.helpers import ...` (NO `import time`, `os`, `sys`, or bare `import skyfleet.helpers`).
- Blocked names on `ast.Load` (never use even as local variables): `open`, `eval`, `exec`, `compile`, `__import__`, `breakpoint`, `globals`, `locals`, `memoryview`, `setattr`, `delattr`, `SystemExit`, `KeyboardInterrupt`, `BaseException`.
- Hard runtime limits per scenario: `init + select_fleet <= 5,000 ms` CPU; total `decide()` (240 ticks) `<= 30,000 ms` CPU; single tick `<= 2,000 ms` wall clock. Target `< 8,000 ms` total CPU and `< 150 ms` max tick via deterministic pruning caps (`TOP_K = 12`, `MAX_PAIRS = 24`, `MAX_ROLLOUTS = 240`).
- 100% deterministic frame-by-frame and event-log parity verified by `py run.py --bot <file>.py --check --all`.
- Every emitted action carries a concise causal `"debug_label"` (`<= 32` chars).

## Review Focus

Five subtle failure modes implied by the spec and engine that must be explicitly pinned by automated tests:

1. **Observation battery rounding vs `1e-6` crash cliff (`EC-01`):** `state["drones"][i]["battery"]` is rounded to 3 decimals, so true engine battery can be `0.0005` lower than observed; landing at a hub with `battery < drain - 1e-6` crashes permanently. -> Pinned in **Task 3** (`test_safety_shield_rounding_cliff`).
2. **Wind-compensated aim clamping at map corners `[0, 1000]` (`EC-05`):** Subtracting `0.35 * wind` near `x = 0` or `x = 1000` produces out-of-bounds coordinates (`+1 invalid_actions`) unless clamped and re-checked. -> Pinned in **Task 2** (`test_perimeter_aim_clamps_under_corner_gale`).
3. **Mid-flight order expiration silent removal (`EC-13`):** Past `expire_tick`, `engine.py` deletes orders from `drone["cargo"]` on step 5; stale controller cargo references emit invalid `DELIVER`/`UNLOAD`. -> Pinned in **Task 3** (`test_prevalidator_drops_expired_cargo_refs`).
4. **All hubs simultaneously in `"OUTAGE"` (`EC-12`):** Requiring `power_status != "OUTAGE"` for return hubs yields `[]` and crashes drones instead of docking at `0.0` drain to ride out the blackout. -> Pinned in **Task 3** (`test_safety_shield_docks_at_outage_hub_when_all_out`).
5. **Blind tick-0 budget/size extremes (`EC-21`, `EC-22`):** Tight unseen budgets (`fleet_budget = 340` or `550`), `max_fleet_size = 4`, or single-hub maps must never trigger `DRAFT_INVALID` (`0.0` score) or zero-division errors. -> Pinned in **Task 4** (`test_drafter_extreme_budgets_and_single_hub`).

---

## File Map (Clean Separation: Single Deliverable + Local Test Suite)

- **Modify (Deliverable):** `bot.py` (at freeze, copy/verify as `<team_code>.py` — single self-contained file containing all 6 internal classes/sections + `SkyFleetController`)
- **Create (Local Tests Only — never submitted):**
  - `tests/synthetic_maps.py` — Deterministic generator for 7 unseen private-style stress scenarios (`syn_01_tight_budget`, `syn_02_heavy_cargo`, `syn_03_rotating_blackout`, `syn_04_multi_recon`, `syn_05_archipelago_relay`, `syn_06_205_order_storm`, `syn_07_single_hub_gale`)
  - `tests/test_eval_harness.py` — Full 4-public + 7-synthetic composite evaluator, timing guard, and renamed-hub invariance check
  - `tests/test_sandbox.py` — AST security (`validate_bot_source`), restricted-builtins load, and determinism check
  - `tests/test_physics_router.py` — Exact `WorldPredictor` & `HazardRouter` parity vs `SimulationEngine.step`
  - `tests/test_safety_shield.py` — `SafetyShield` PNR & `PreValidator` zero-crash / zero-invalid tests
  - `tests/test_drafter.py` — `TopologyFleetDrafter` budget, pad-cap, statelessness, and `HEAVY -> RUNNER -> SCOUT` order tests
  - `tests/test_bundler.py` — 1–2 stop bundle generation, perishable-first ordering, and recon sweep tests
  - `tests/test_relay.py` — Stateless monotone relay gating, anti-cycle, and 0-tick `UNLOAD -> LOAD` handoff tests
  - `tests/test_dispatcher.py` — Regret-2 heavy-class protection, on-time SLA cliff, blackout pre-charge, and exception fallback tests

---

### Task 1: Synthetic 7-Private-Map Generator & Eval Harness

**Files:**
- Create: `tests/synthetic_maps.py`
- Create: `tests/test_eval_harness.py`
- Create: `tests/test_sandbox.py`

**Interfaces:**
- Produces in `tests/synthetic_maps.py`:
  - `build_synthetic_suite() -> list[dict[str, Any]]` (returns 7 valid `SimulationEngine`-compatible scenario dicts covering tight `550 cr` budget, `>7.5kg` heavy-dominant orders, 4-pad rotating multi-hub blackouts, 3-zone multi-recon, `archipelago` 3-island relay chain, 205-order dual-surging-storm peak CPU stress, and 1-hub extreme gale)
  - `evaluate_controller_on_scenarios(bot_path: Path, scenarios: list[dict[str, Any]]) -> dict[str, Any]` (returns per-map score, `avg`, `min`, `final = 0.7*Avg + 0.3*Min`, `max_tick_ms`, `total_cpu_ms`, `crashes`, `nfz_violations`, `invalid_actions`)

- [ ] **Step 1: Write failing test for synthetic suite validity & sandbox checker**
  In `tests/test_sandbox.py`, write `test_ast_security_clean()` calling `skyfleet.security.validate_bot_source(Path("bot.py").read_text("utf-8"))` and asserting `(ok, errs) == (True, [])`.
  In `tests/test_eval_harness.py`, write `test_synthetic_suite_loads_in_engine()` asserting `len(build_synthetic_suite()) == 7`, every scenario runs 240 ticks cleanly in `SimulationEngine`, and includes a 205-order map (`syn_06_205_order_storm`), a `550`-credit map (`syn_01_tight_budget`), an `archipelago` relay map (`syn_05_archipelago_relay`), and a 1-hub map (`syn_07_single_hub_gale`).

- [ ] **Step 2: Run tests to verify RED**
  Run: `py -m pytest tests/test_eval_harness.py tests/test_sandbox.py -v`
  Expected: `test_eval_harness.py` FAILS with `ModuleNotFoundError: No module named 'tests.synthetic_maps'`.

- [ ] **Step 3: Implement `build_synthetic_suite()` and `evaluate_controller_on_scenarios()` in `tests/synthetic_maps.py`**
  Use fixed `random.Random(seed)` per scenario so all 7 synthetic maps are 100% reproducible. Match exact JSON schema of `scenarios/pub_01_valley_ops.json` (`id`, `name`, `biome`, `seed`, `max_ticks`, `fleet_budget`, `max_fleet_size`, `default_fleet`, `hubs`, `storms`, `wind_schedule`, `no_fly_zones`, `hub_blackouts`, `recon_zones`, `orders`, `hidden_orders`). Ensure `syn_05_archipelago_relay` places 3 island hubs (`(130, 500)`, `(500, 500)`, `(870, 500)`) with cross-archipelago orders requiring `H1 -> H2 -> drop` relays.

- [ ] **Step 4: Run tests to verify GREEN and record baseline synthetic score**
  Run: `py -m pytest tests/test_eval_harness.py tests/test_sandbox.py -v -s`
  Expected: PASS; prints baseline starter `bot.py` scores across all 4 public + 7 synthetic maps.

- [ ] **Step 5: Commit**
  `git add tests/synthetic_maps.py tests/test_eval_harness.py tests/test_sandbox.py && git commit -m "test: add synthetic 7-private-map suite and sandbox eval harness"`

---

### Task 2: `WorldPredictor` & Exact Forward `HazardRouter` (Wind-Compensated Perimeter Aiming + Tangent Detours)

**Files:**
- Modify: `bot.py` (add `WorldPredictor` and `HazardRouter` internal classes)
- Test: `tests/test_physics_router.py`

**Interfaces:**
- Consumes: `skyfleet.helpers` (`DRONE_SPECS`, `WIND_DRIFT_FACTOR`, `STORM_WIND_COUPLING`, `STORM_SPEED_MULT`, `STORM_BATTERY_MULT`, `NFZ_SPEED_MULT`, `NFZ_EXTRA_DRAIN`, `DIST_DRAIN_COEFF`, `WEIGHT_DRAIN_COEFF`, `HUB_DOCK_RADIUS`, `DELIVERY_RADIUS`, `distance`, `segment_intersects_circle`, `in_storm`, `intersects_storm`, `in_nfz`, `intersects_nfz`)
- Produces in `bot.py`:
  - `class WorldPredictor`:
    - `__init__(self, state: dict, horizon: int = 55) -> None`
    - `wind_at(self, tau: int) -> tuple[float, float]`
    - `storms_at(self, tau: int) -> list[dict]`
    - `active_nfzs_at(self, tau: int) -> list[dict]`
    - `hub_outage_at(self, hub_id: str, tau: int) -> bool`
  - `class HazardRouter`:
    - `aim_perimeter_point(sx: float, sy: float, tx: float, ty: float, stop_radius: float, next_xy: tuple[float, float] | None = None) -> tuple[float, float]`
    - `wind_compensated_cmd(sx: float, sy: float, qx: float, qy: float, eff_speed: float, wx: float, wy: float) -> tuple[float, float, float, float]` (returns `(cmd_x, cmd_y, next_x, next_y)` with `cmd_x, cmd_y` strictly clamped to `[0.0, 1000.0]`)
    - `step_physics(sx: float, sy: float, cmd_x: float, cmd_y: float, drone_class: str, payload_w: float, wx: float, wy: float, storms: list[dict], active_nfzs: list[dict]) -> tuple[float, float, float, int]` (returns `(nx, ny, drain, nfz_hit)`)
    - `plan_leg(predictor: WorldPredictor, start_tick: int, sx: float, sy: float, tx: float, ty: float, stop_radius: float, drone_class: str, payload_w: float, max_steps: int = 50, next_xy: tuple[float, float] | None = None) -> dict` (returns `{"ok": bool, "ticks": int, "battery": float, "nfz_hits": int, "end_x": float, "end_y": float, "first_cmd": tuple[float, float] | None, "swept_recons": tuple[str, ...]}`)

- [ ] **Step 1: Write failing unit tests in `tests/test_physics_router.py`**
  - `test_rollout_matches_engine`: Run `WorldPredictor` + `HazardRouter.step_physics` for 15 ticks on `pub_02_gale_corridor` (including wind shift and surging storm wall bounce) and assert predicted `(x, y)` matches `SimulationEngine` within `1e-2` and predicted `drain` matches within `1e-2`.
  - `test_perimeter_aim_clamps_under_corner_gale` (**Review Focus #2**): Target at `(2.0, 998.0)` with wind `(-20.0, 20.0)`; assert `0.0 <= cmd_x <= 1000.0`, `0.0 <= cmd_y <= 1000.0`, and `math.isfinite`.
  - `test_perimeter_docking_saves_distance`: Verify `wind_compensated_cmd` lands within `19.2` u of delivery target and `24.2` u of hub on the arrival step under `wind = (18.0, -12.0)`.
  - `test_nfz_warning_detour_zero_hits`: Place a `WARNING` NFZ activating in 4 ticks directly between `(200, 500)` and `(800, 500)`; assert `plan_leg` returns `nfz_hits == 0` via tangent bypass waypoint.

- [ ] **Step 2: Run tests to verify RED**
  Run: `py -m pytest tests/test_physics_router.py -v`
  Expected: FAIL (`ImportError: cannot import name 'WorldPredictor'`).

- [ ] **Step 3: Implement `WorldPredictor` and `HazardRouter` in `bot.py`**
  Mirror `skyfleet/engine.py:425-475` storm drift & wall bounce (`nx < 0` -> `-nx, vx = -vx`) and conservative 5-tick surge radius ramp; mirror `skyfleet/engine.py:697-760` exact move drain formula; generate left/right tangent bypass waypoints at `R + 10.0` (clamped to `[10.0, 990.0]`) whenever direct leg hits an active/imminent NFZ or storm, preferring zero-NFZ legs first and minimum `(ticks, battery)` second.

- [ ] **Step 4: Run tests and AST check to verify GREEN**
  Run: `py -m pytest tests/test_physics_router.py tests/test_sandbox.py -v`
  Expected: All PASS.

- [ ] **Step 5: Commit**
  `git add bot.py tests/test_physics_router.py && git commit -m "feat: add WorldPredictor and wind-compensated HazardRouter"`

---

### Task 3: `SafetyShield` (1-Step PNR Override) & Zero-Invalid `PreValidator`

**Files:**
- Modify: `bot.py` (add `SafetyShield` and `prevalidate_actions`)
- Test: `tests/test_safety_shield.py`

**Interfaces:**
- Consumes: `WorldPredictor`, `HazardRouter`
- Produces in `bot.py`:
  - `class SafetyShield`:
    - `best_recovery_hub(predictor: WorldPredictor, start_tick: int, sx: float, sy: float, drone_class: str, payload_w: float, hubs: list[dict], prefer_powered: bool = True) -> dict | None`
    - `enforce(predictor: WorldPredictor, state: dict, drone: dict, proposed_action: dict) -> dict` (simulates proposed 1-tick action, verifies `d_next` at `tick + 1` still reaches a hub with `battery >= 2.5 + 0.01` rounding slack; otherwise returns emergency `rtb_shield` `MOVE` or docked `IDLE`)
  - `prevalidate_actions(actions: list[dict], state: dict, draft_index: dict[str, int]) -> list[dict]` (enforces `type(actions) is list`, unique `drone_id`, finite `[0, 1000]` `MOVE`, `<= 25.0 - 1e-4` hub actions, `<= 20.0 - 1e-4` `DELIVER`, live cargo/order availability including same-tick `UNLOAD -> LOAD` only when `idx_unloader < idx_loader`, and `debug_label <= 32` chars)

- [ ] **Step 1: Write failing unit tests in `tests/test_safety_shield.py`**
  - `test_safety_shield_rounding_cliff` (**Review Focus #1**): Drone has observed `battery = drain_to_hub + 0.0004`; assert `SafetyShield.enforce` overrides outward `MOVE` to immediate `rtb_shield`.
  - `test_safety_shield_docks_at_outage_hub_when_all_out` (**Review Focus #4**): All hubs have `power_status == "OUTAGE"`; drone low on battery must return `MOVE` to nearest hub (or docked `IDLE` with `0` drain), never crash.
  - `test_prevalidator_drops_expired_cargo_refs` (**Review Focus #3**): Proposed `DELIVER` references an order no longer in `drone["cargo"]` or `state["orders"]`; assert `prevalidate_actions` converts it safely to `IDLE` (`0` invalid actions).
  - `test_plain_list_unique_drones` & `test_debug_labels_present_and_le32`: Verify deduplication, clamping, and `<= 32` char label sanitization.

- [ ] **Step 2: Run tests to verify RED**
  Run: `py -m pytest tests/test_safety_shield.py -v`
  Expected: FAIL (`ImportError`).

- [ ] **Step 3: Implement `SafetyShield` and `prevalidate_actions` in `bot.py`**
  Ensure airborne `DELIVER` checks `battery >= deliver_drain + rtb_drain + 2.5` BEFORE emitting `DELIVER` (preventing kamikaze crash `EC-03`). Ensure `SafetyShield` prefers NFZ-free powered recovery hubs, falling back to NFZ-free outage hubs, and only permits an NFZ crossing if ALL NFZ-free hubs would cause a `-20%` crash.

- [ ] **Step 4: Run tests to verify GREEN**
  Run: `py -m pytest tests/test_safety_shield.py tests/test_sandbox.py -v`
  Expected: All PASS.

- [ ] **Step 5: Commit**
  `git add bot.py tests/test_safety_shield.py && git commit -m "feat: add SafetyShield PNR override and zero-invalid PreValidator"`

---

### Task 4: Topology- & Pad-Aware Tick-0 Fleet Drafter (`HEAVY -> RUNNER -> SCOUT`)

**Files:**
- Modify: `bot.py` (`TopologyFleetDrafter` wired into `SkyFleetController.select_fleet`)
- Test: `tests/test_drafter.py`

**Interfaces:**
- Consumes: `DRONE_SPECS`, `distance`
- Produces in `bot.py`:
  - `draft_fleet(config: dict) -> list[dict] | None` (pure stateless helper called by `SkyFleetController.select_fleet`)

- [ ] **Step 1: Write failing unit tests in `tests/test_drafter.py`**
  - `test_drafter_extreme_budgets_and_single_hub` (**Review Focus #5**): Parametrize `fleet_budget in [80, 150, 340, 550, 750, 1000, 1100, 1600]`, `max_fleet_size in [1, 4, 14]`, and `1..5` hubs; verify `validate_fleet_draft()` returns `errors == []` on every case, `type(draft) is list`, and `budget >= 340` & `max_fleet_size >= 3` includes at least `1 HEAVY`, `1 RUNNER`, `1 SCOUT`.
  - `test_draft_order_heavy_runner_scout`: Assert every drafted fleet satisfies `order_rank(draft[i]) <= order_rank(draft[i+1])` where `HEAVY=0, RUNNER=1, SCOUT=2`.
  - `test_pad_cap_limits_fleet_on_low_pad_map`: On `pub_03_cold_chain_surge` (`2+2+1 = 5` pads, `1000` budget), assert `len(draft) <= 9` and total spent `>= 940`.
  - `test_select_fleet_stateless`: Verify calling `select_fleet` sets no instance attributes required by `__init__`/`decide`.

- [ ] **Step 2: Run tests to verify RED**
  Run: `py -m pytest tests/test_drafter.py -v`
  Expected: FAIL.

- [ ] **Step 3: Implement `draft_fleet(config)` and connect `SkyFleetController.select_fleet`**
  Compute `P_total`, `P_surviving`, `10x10` Voronoi `D_90`, and hub MST gap `D_mst`. Cap drone count near `min(max_fleet_size, max(3, int(round(1.75 * P_total))))`, hedge `>= 1` of each class when affordable, fill & upgrade remaining credits to spend `>= 96%` of budget, sort strictly `HEAVY -> RUNNER -> SCOUT`, assign `home_hub` proportional to `charge_pads` (placing a `SCOUT` closest to any `initial_recon_zones`), and wrap in `try/except Exception: return None`.

- [ ] **Step 4: Run tests to verify GREEN**
  Run: `py -m pytest tests/test_drafter.py tests/test_sandbox.py -v`
  Expected: All PASS.

- [ ] **Step 5: Commit**
  `git add bot.py tests/test_drafter.py && git commit -m "feat: add pad-capped topology-aware HEAVY->RUNNER->SCOUT fleet drafter"`

---

### Task 5: 1–2 Stop Candidate Bundler, Perishable Sequencer & Recon Sweeper

**Files:**
- Modify: `bot.py` (add `CandidateGenerator`)
- Test: `tests/test_bundler.py`

**Interfaces:**
- Consumes: `WorldPredictor`, `HazardRouter`
- Produces in `bot.py`:
  - `class CandidateGenerator`:
    - `generate_hub_bundles(hub: dict, orders: list[dict], max_payload: float, tick: int, max_ticks: int) -> list[tuple[dict, ...]]` (deterministic top `TOP_K = 12` 1-stop + up to `MAX_PAIRS = 24` co-directional 2-stop pairs `dist <= 240` or angle `< 45 deg`, with perishables sequenced first!)
    - `generate_recon_tasks(state: dict, initial_recons: list[dict]) -> list[dict]` (virtual `SCAN` tasks for active or `active_tick - tick <= 4` unscanned recon zones with `max_ticks - tick >= 22`)

- [ ] **Step 1: Write failing unit tests in `tests/test_bundler.py`**
  - `test_perishable_sequenced_first`: Given 1 perishable order and 1 non-perishable order at the same hub within `120u`, assert generated 2-stop candidate visits the perishable order FIRST (or ranks perishable-first higher when evaluating exact freshness).
  - `test_pair_pruning_caps_on_205_orders`: Feed `100` orders at one hub; assert `len(bundles) <= 12 + 24` and execution time `< 2 ms`.
  - `test_recon_sweep_unlocks_early`: Verify `generate_recon_tasks` emits a `SCAN` task targeting `sensor_radius - 4.0` from `(rz.x, rz.y)` at `active_tick` and suppresses scans when `< 22` ticks remain.

- [ ] **Step 2: Run tests to verify RED**
  Run: `py -m pytest tests/test_bundler.py -v`
  Expected: FAIL.

- [ ] **Step 3: Implement `CandidateGenerator` in `bot.py`**
  Sort per-hub orders deterministically by `(-priority_weight * base_reward / max(1, slack), order_id)`. Filter out orders whose `expire_tick <= tick + 1` or `weight > max_payload`. For 2-stop pairs `(a, b)`, enforce `a.weight + b.weight <= max_payload + 1e-6`, check `dist(a, b) <= 240.0` or angular cosine `>= 0.70`, and order perishable first (or nearer-deadline first if both perishable).

- [ ] **Step 4: Run tests to verify GREEN**
  Run: `py -m pytest tests/test_bundler.py tests/test_sandbox.py -v`
  Expected: All PASS.

- [ ] **Step 5: Commit**
  `git add bot.py tests/test_bundler.py && git commit -m "feat: add pruned 1-2 stop bundler, perishable sequencer, and recon planner"`

---

### Task 6: Stateless Monotone Relay Generator & 0-Tick Handoff Coordinator

**Files:**
- Modify: `bot.py` (add `RelayGenerator` & same-tick virtual-availability handoff)
- Test: `tests/test_relay.py`

**Interfaces:**
- Consumes: `WorldPredictor`, `HazardRouter`
- Produces in `bot.py`:
  - `generate_relay_candidates(predictor: WorldPredictor, state: dict, hub: dict, orders: list[dict], drone_class: str, max_payload: float) -> list[dict]` (returns relay leg tasks `{"kind": "RELAY", "from_hub": str, "to_hub": str, "orders": list[dict]}`)

- [ ] **Step 1: Write failing unit tests in `tests/test_relay.py`**
  - `test_monotone_gate_prevents_cycles`: On a symmetric triangle of hubs, assert no order can be relayed `H1 -> H2` and then back `H2 -> H1`.
  - `test_frontier_and_archipelago_relays`: On `pub_04_frontier_relay` and `syn_05_archipelago_relay`, verify range-impossible orders (`dist(H1, drop) > 800`, `dist(H3, drop) < 420`) generate valid `H1 -> H3` relay candidates, while perishable orders are NEVER relayed under optional Gate 2 (only Gate 1 hard range necessity).
  - `test_same_tick_handoff_zero_invalid`: Run `SimulationEngine.step` with `D01_H` executing `UNLOAD("H3", [oid])` and `D08_S` executing `LOAD("H3", [oid])` on the exact same tick; assert `invalid_actions == 0` and `oid in D08_S["cargo"]`.

- [ ] **Step 2: Run tests to verify RED**
  Run: `py -m pytest tests/test_relay.py -v`
  Expected: FAIL.

- [ ] **Step 3: Implement `generate_relay_candidates` and same-tick `virtual_available` tracking in `bot.py`**
  Enforce strict monotone progress (`dist(H_bridge, drop) <= 0.62 * dist(H_cur, drop)` and `< dist(H_cur, drop) - 180.0`), Gate 1 (single-hop battery infeasible for lightest capable class while 2-leg relay is feasible) or Gate 2 (non-perishable batch of `2..4` orders from backlogged hub `>= 5` waiting into non-outage `H_bridge`), and strictly require `idx(loader) > idx(unloader)` for same-tick handoff.

- [ ] **Step 4: Run tests to verify GREEN**
  Run: `py -m pytest tests/test_relay.py tests/test_sandbox.py -v`
  Expected: All PASS.

- [ ] **Step 5: Commit**
  `git add bot.py tests/test_relay.py && git commit -m "feat: add stateless monotone relay generator and 0-tick handoff"`

---

### Task 7: `Regret2Dispatcher` (Exact Scoring Marginal Rate, Pad/Blackout Charging & Exception Fallback)

**Files:**
- Modify: `bot.py` (wire complete `SkyFleetController.__init__` and `decide` with `Regret2Dispatcher` + `SafetyShield` + `PreValidator` + `try/except Exception` fallback)
- Test: `tests/test_dispatcher.py`

**Interfaces:**
- Consumes: `WorldPredictor`, `HazardRouter`, `SafetyShield`, `prevalidate_actions`, `CandidateGenerator`, `generate_relay_candidates`
- Produces in `bot.py`:
  - Complete `SkyFleetController` passing all contract, physics, safety, and scoring tests.

- [ ] **Step 1: Write failing unit tests in `tests/test_dispatcher.py`**
  - `test_regret2_protects_heavy_cargo`: With `D01_H` (`16 kg`) and `D02_S` (`4 kg`) at `H1`, and `O1` (`2 kg CRITICAL`, reward `150`) + `O2` (`12 kg CRITICAL`, reward `140`), assert `D01_H` loads `O2` and `D02_S` loads `O1`.
  - `test_ontime_cliff_prioritization`: Between an on-time `URGENT` order (`t_deliv <= deadline`) and a late grace-window `URGENT` order (`t_deliv > deadline`) at equal distance, assert the on-time order is chosen strictly first.
  - `test_blackout_warning_precharge`: When `hub["power_status"] == "WARNING"` (`blackout_in == 5`) and docked drone is at `60%` battery, assert drone chooses `CHARGE` (`debug_label="pre_bo_chg"`).
  - `test_exception_fallback_survives`: Monkeypatch an internal helper to raise `RuntimeError("boom")`; assert `controller.decide(state)` catches `Exception` and returns a valid plain `list[dict]` with `0` invalid actions.

- [ ] **Step 2: Run tests to verify RED**
  Run: `py -m pytest tests/test_dispatcher.py -v`
  Expected: FAIL.

- [ ] **Step 3: Implement `Regret2Dispatcher` and wire full `SkyFleetController.decide()` in `bot.py`**
  - Track running `useful_work`, `battery_used`, `delivered_count`, and online `W_tot` estimate across ticks.
  - Score every feasible `(drone, task)` rollout via exact `scoring.py` finite-difference `(delta_reward_pts + delta_eff_pts) / max(1.0, flight_ticks + (bat_used / 9.0) * pad_pressure_mult)`, adding `+8%` commitment hysteresis for empty drones mid-transit and deadline-rescue boost (`<= 1.25x`) for expiring on-time `CRITICAL`/`URGENT` orders.
  - Run loop-free Regret-2 assignment (`best_rate + 0.5 * (best_rate - second_best_rate)`), enforcing `MAX_ROLLOUT_EVALS = 240` deterministic budget.
  - Run `SafetyShield.enforce` per drone, then `prevalidate_actions`, wrapped inside `try: ... except Exception: return _safe_fallback(state)`.

- [ ] **Step 4: Run full pytest suite + `py run.py --check --all`**
  Run: `py -m pytest tests/ -v` and `py run.py --check --all`
  Expected: 100% pytest PASS, `[RESULT] All pre-submission checks PASSED.`, **`0` crashes, `0` NFZ hits, `0` invalid actions**, strong public + synthetic aggregate lift over `151.51` baseline.

- [ ] **Step 5: Commit**
  `git add bot.py tests/test_dispatcher.py && git commit -m "feat: complete Regret2Dispatcher with exact scoring rate and fail-safe"`

---

### Task 8: Bounded Generalization Benchmark Loop, Pre-Submission Gate & Video Replay Export

**Files:**
- Modify: `bot.py` (only kept winning single-hypothesis improvements)
- Create: `<team_code>.py` (verified final copy once user supplies `<team_code>`)
- Create: `analysis/BENCHMARK_LEDGER.md` (run ledger per `benchmark-optimization-loop`)

**Interfaces:**
- Consumes: `tests/synthetic_maps.py`, `run.py`, `analysis/EVAL_AND_OPTIMIZATION_LOOP.md`
- Produces: Frozen `<team_code>.py`, verified `analysis/BENCHMARK_LEDGER.md`, and Compare-Mode replay JSONs (`viewer/baseline_pub04.json`, `viewer/final_pub04.json`, `viewer/final_pub03.json`).

- [ ] **Step 1: Run bounded one-hypothesis optimization loop (`<= 8` focused variants max)**
  Test one hypothesis at a time (e.g., charge target threshold, pad pressure multiplier, 2-stop pair cone threshold, relay Gate 2 backlog threshold, recon pre-staging offset), logging every variant in `analysis/BENCHMARK_LEDGER.md`. **Anti-Goodhart promotion gate:** promote ONLY if (a) `0` crashes, `0` NFZ hits, `0` invalid actions, (b) `py run.py --check --all` passes 100% deterministic with `< 8,000 ms` CPU, AND (c) **7-map synthetic unseen aggregate improves without regressing public `Min`**.

- [ ] **Step 2: Run full independent verification (`verification-before-completion`)**
  Run:
  - `py -m pytest tests/ -v`
  - `py run.py --bot <team_code>.py --all --no-snapshots`
  - `py run.py --bot <team_code>.py --check --all`
  - `git diff skyfleet/ scenarios/ run.py` (must be empty!)
  Expected: Exit code `0` on all commands; `0` crashes, `0` NFZ hits, `0` invalid actions; `100%` determinism.

- [ ] **Step 3: Export Viewer v2 Compare-Mode replays for the 30% Explanatory Video**
  Run:
  - `py run.py --bot <team_code>.py --scenario pub_04_frontier_relay --save-replay viewer/final_pub04.json`
  - `py run.py --bot <team_code>.py --scenario pub_03_cold_chain_surge --save-replay viewer/final_pub03.json`
  - `py run.py --bot <team_code>.py --scenario pub_02_gale_corridor --save-replay viewer/final_pub02.json`
  Verify JSON files exist and load cleanly in Viewer v2 (`V` Presentation Mode).

- [ ] **Step 4: Commit frozen submission & ledger**
  `git add bot.py <team_code>.py analysis/BENCHMARK_LEDGER.md && git commit -m "chore: freeze verified Decode the Storm controller and benchmark ledger"`

---

## Plan Self-Review (`writing-plans` Checklist)
1. **Spec Coverage:** Every module in `analysis/ARCHITECTURE.md` (`TopologyFleetDrafter`, `WorldPredictor`, `HazardRouter`, `SafetyShield` + `PreValidator`, `CandidateGenerator`, `RelayGenerator`, `Regret2Dispatcher`) and all 32 requirements in `analysis/REQUIREMENTS.md` map 1-to-1 to Tasks 1–8.
2. **Step Scan:** Every step gives exact file paths, concrete Python signatures, concrete test names/assertions, and exact shell verification commands.
3. **Type Consistency:** `WorldPredictor`, `HazardRouter`, `SafetyShield`, `prevalidate_actions`, `draft_fleet`, `CandidateGenerator`, and `generate_relay_candidates` match verbatim across every `Consumes` and `Produces` block.
4. **Review Focus:** All 5 high-risk failure modes (`EC-01`, `EC-05`, `EC-12`, `EC-13`, `EC-21/22`) are pinned to named unit tests in Tasks 2, 3, and 4.
5. **Proportion:** Concise signatures and assertions only — zero premature production code written before user approval.
