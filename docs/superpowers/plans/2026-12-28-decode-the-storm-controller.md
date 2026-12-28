# Decode the Storm Controller Implementation Plan (v2 — Hardened)

> **For agentic workers:** REQUIRED SUB-SKILL: Use `superpowers:subagent-driven-development` or `superpowers:executing-plans` to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a deterministic, sandbox-compliant, zero-crash single-file `SkyFleetController` (`<team_code>.py`, developed in `bot.py` and exported cleanly) maximizing the Final Round composite (`60%` 7 unseen private maps + `10%` 4 public maps under `0.70*Avg + 0.30*Min`, plus legible Viewer v2 replays for the `30%` explanatory video).

**Architecture:** Scoped Deterministic Architecture B (v2) inside one Python `3.9+` file with 6 clean modules: `TopologyFleetDrafter` (full-budget spend, `default_fleet` heavy floor, `HEAVY -> RUNNER -> SCOUT` order), `WorldPredictor` (`wind(tau+1)` storms, conditional wall bounces, stateful `first_warn+10` / ramp-down surges), `HazardRouter` (hazard-aware `19.2u/24.2u` rim aiming, edge-clamped inward fallback, guarded crabbing `<= 0.95`, 4-pt offset detours, AABB pre-filter), `CandidateGenerator` (2-stage funnel + per-tick `(hub, class, oid)` memoization, 1–2 stop perishable-first bundles + `O(K)` 3rd-stop append, cargo-loaded pit-stop recharge, multi-hop hub BFS monotone relays with 2-leg objective, smart recon timing), `Regret2Dispatcher` (projected-final efficiency linearization, Bayesian-shrunk `W_tot`, late `recharge_ticks -> 0`, backlog-weighted return hubs, 1-pad `CHARGE` serialization), and `SafetyShield` + Sequential `PreValidator` (post-deliver payload subtraction, `24.995/19.995` rounding defense, exact unrounded weight sum, storm/NFZ-verified end-of-horizon hover survival, `D01..D14` sequential `virtual_available` handoff, `try/except Exception` fail-safe).

**Tech Stack:** Python `3.9+` (`from __future__ import annotations`), stdlib (`math`, `heapq`, `collections`, `itertools`, `random`, `typing`), `skyfleet.helpers` (allowed), `pytest` (local tests only — collapsed to 2 lean files to save ~60 min for tuning & 30% video).

**Spec:** `analysis/ARCHITECTURE.md` (supported by `analysis/REQUIREMENTS.md` and `analysis/EDGE_CASES.md`).

## Global Constraints

- Single UTF-8 `.py` controller file defining `class SkyFleetController` (`select_fleet`, `__init__`, `decide`); NEVER modify `skyfleet/`, `scenarios/`, or `run.py`.
- `select_fleet(self, config)` MUST be stateless and return `None` or a plain `list[dict]`; `decide(self, state)` MUST return a plain `list[dict]` (never `tuple`). Keep `__init__ < 15 ms` (runs twice on custom draft under `5,000 ms` init CPU cap, `run.py:160-207`).
- Allowed imports ONLY: `__future__`, `math`, `heapq`, `collections`, `itertools`, `statistics`, `random`, `dataclasses`, `typing`, `functools`, `bisect`, `copy`, `enum`, `json`, safe `numpy`, `from skyfleet.helpers import ...` (NO `import time`, `os`, `sys`, or bare `import skyfleet.helpers`).
- Blocked names on `ast.Load` (never use even as loop/local variables): `open`, `eval`, `exec`, `compile`, `__import__`, `breakpoint`, `globals`, `locals`, `memoryview`, `setattr`, `delattr`, `SystemExit`, `KeyboardInterrupt`, `BaseException`.
- Hard runtime limits: `load + draft + 2x init <= 5,000 ms` CPU; total `decide()` `<= 30,000 ms` CPU; single tick `<= 2,000 ms` wall. Target `< 8,000 ms` total CPU & `< 150 ms` max wall on 205-order maps using 2-stage funnel + memoization + `__slots__`/tuples.
- Cross-process `PYTHONHASHSEED` determinism: always `sorted(...)` over sets + explicit `(order_id, drone_id, hub_id)` tie-breakers; verified by `py run.py --bot <file>.py --check --all`.
- Every emitted action carries a concise causal `"debug_label"` (`<= 32` chars).

## Review Focus (Pinned Directly in `tests/test_invariants.py`)

Six high-risk failure modes verified against `skyfleet/engine.py` & `scoring.py`, each pinned by an explicit invariant test:

1. **3-decimal rounding on `x, y, battery, payload_weight` (`EC-01`, `engine.py:693-695,864`):** Radial error up to `0.000707 u` breaks `1e-4` margins; `PreValidator` must enforce `<= 24.995` / `<= 19.995` and sum exact unrounded `order["weight"]` over `drone["cargo"]`. -> Pinned in **Task 3**.
2. **Edge-clamped wind aim & `HEAVY` storm+NFZ crabbing stall (`EC-04/05`, `engine.py:783-798`):** Clamping `Q - W` at `x = 0/1000` can overshoot the delivery rim, and `|W_perp| >= eff_speed` (`6.05 < 7.45`) causes `math.sqrt(negative)`. -> Pinned in **Task 2**.
3. **Storm `wind(tau+1)` offset, conditional bounce signs & 10-tick surge delay (`EC-07`, `engine.py:441-505,1042-1043`):** Premature surge ramping or wrong bounce signs break rollout parity. -> Pinned in **Task 2**.
4. **Post-`DELIVER` payload drop + exact-zero airborne `DELIVER` crash (`EC-03`, `engine.py:944-962,1075-1080`):** Aborting loaded on `12 kg HEAVY` burns `+13` MORE battery than delivering; `battery == 0.30` airborne delivers then crashes at `0.0`. -> Pinned in **Task 3**.
5. **Early-game `coverage_factor` & running `(U_t, B_t)` distortion (`EC-18`, `scoring.py:114-142`):** Finite-differencing running `(U_t, B_t, D_t)` gives junk `STANDARD` orders a `+2.05 pt` phantom bonus that beats `4x CRITICAL` at ticks `0..60`. -> Pinned in **Task 7**.
6. **Low-budget `230..339`, low-pad budget waste, `0`-pad hubs, `100%` heavy private maps & 1-pad ping-pong (`EC-11/21`, `engine.py:1027`):** Must spend full budget on low-pad maps via big batteries, blend `default_fleet` heavy floor, guard `0` pads, and serialize `CHARGE <= charge_pads`. -> Pinned in **Tasks 4 & 7**.

---

## Lean 2-File Test Layout (Saves ~60 min vs 9 Test Files)

- **Modify (Deliverable):** `bot.py` (exported & frozen as `<team_code>.py` at H3.5)
- **Create (Local Tests Only — never submitted):**
  - `tests/eval_suite.py` — Deterministic generator for 7 synthetic unseen private-style maps (`syn_01_tight_budget`, `syn_02_heavy_cargo`, `syn_03_rotating_blackout`, `syn_04_multi_recon`, `syn_05_archipelago_relay`, `syn_06_205_order_storm`, `syn_07_single_hub_gale`), 1-command 11-map composite/timing/AST/cross-process-determinism/renamed-hub benchmark runner.
  - `tests/test_invariants.py` — Focused unit & engine-parity tests pinning all 6 Review Focus failure modes + pit-stop recharge, multi-hop BFS relay, sequential `D01..D14` handoff, end-of-horizon hover survival, Regret-2 heavy protection, and exception fallback.

---

### Task 1: Lean 7-Map Synthetic Suite & 11-Map Eval Harness

**Files:**
- Create: `tests/eval_suite.py`
- Create: `tests/test_invariants.py` (scaffold with AST security test)

**Interfaces:**
- Produces in `tests/eval_suite.py`:
  - `build_synthetic_suite() -> list[dict[str, Any]]` (7 valid `SimulationEngine` maps: `syn_01_tight_budget` [`550` cr], `syn_02_heavy_cargo` [55% `>7.5kg`], `syn_03_rotating_blackout` [4 pads, 3 sequential blackouts], `syn_04_multi_recon` [3 recon zones], `syn_05_archipelago_relay` [biome `archipelago`, 3 islands `(130,500),(500,500),(870,500)` requiring multi-hop relays], `syn_06_205_order_storm` [205 orders, 2 surging storms, 22 u/t gale], `syn_07_single_hub_gale` [1 hub + full outage])
  - `evaluate_bot(bot_path: Path) -> dict[str, Any]` (runs all 4 public + 7 synthetic maps, AST `validate_bot_source`, cross-process `PYTHONHASHSEED` determinism check, renamed-hub invariance check, and prints `Public_Final`, `Synth_Final`, `Combined = 0.7*Synth + 0.3*Pub`, crashes, NFZ hits, invalid actions, `max_tick_ms`, `max_total_cpu_ms`)

- [ ] **Step 1: Write `tests/eval_suite.py` and baseline AST test in `tests/test_invariants.py`**
  Include `test_ast_security_and_synthetic_validity()` asserting `validate_bot_source(bot.py)` passes and all 7 synthetic maps run 240 ticks cleanly in `SimulationEngine`.

- [ ] **Step 2: Run pytest & record exact 11-map starter baseline**
  Run: `py -m pytest tests/eval_suite.py tests/test_invariants.py -v -s`
  Expected: PASS; records starter `bot.py` baseline on both 4 public (`151.51`) and 7 synthetic maps.

- [ ] **Step 3: Commit**
  `git add tests/eval_suite.py tests/test_invariants.py && git commit -m "test: add lean 7-map synthetic suite and 11-map eval harness"`

---

### Task 2: `WorldPredictor` & Hazard-Aware `HazardRouter`

**Files:**
- Modify: `bot.py` (add `WorldPredictor` and `HazardRouter`)
- Modify: `tests/test_invariants.py` (add 4 physics/router invariant tests)

**Interfaces:**
- Consumes: `skyfleet.helpers` (`DRONE_SPECS`, `WIND_DRIFT_FACTOR`, `STORM_WIND_COUPLING`, `STORM_SPEED_MULT`, `STORM_BATTERY_MULT`, `NFZ_SPEED_MULT`, `NFZ_EXTRA_DRAIN`, `DIST_DRAIN_COEFF`, `WEIGHT_DRAIN_COEFF`, `HUB_DOCK_RADIUS`, `DELIVERY_RADIUS`, `distance`, `segment_intersects_circle`, `in_storm`, `intersects_storm`, `in_nfz`, `intersects_nfz`)
- Produces in `bot.py`:
  - `class WorldPredictor`: `__slots__`, `__init__(self, state: dict, storm_warn_ticks: dict[str, int], storm_prev_radius: dict[str, float], horizon: int = 55) -> None`, `wind_at(tau: int) -> tuple[float, float]`, `storms_at(tau: int) -> tuple[tuple[float, float, float], ...]` (`(x, y, r)` tuples for speed), `active_nfzs_at(tau: int) -> tuple[tuple[float, float, float], ...]`, `hub_outage_at(hub_id: str, tau: int) -> bool`
  - `class HazardRouter`:
    - `aim_rim_point(sx, sy, tx, ty, stop_radius, storms, active_nfzs, next_xy=None) -> tuple[float, float]` (picks `19.2u` / `24.2u` rim point avoiding storms & active NFZs)
    - `wind_compensated_cmd(sx, sy, tx, ty, qx, qy, stop_radius, eff_speed, wx, wy) -> tuple[float, float, float, float]` (clamped `[0, 1000]`, post-clamp arrival check with inward center fallback, guarded crabbing `clamp(W_perp/eff_speed, -0.95, 0.95)`)
    - `step_physics(sx, sy, cmd_x, cmd_y, drone_class, payload_w, wx, wy, storms, active_nfzs) -> tuple[float, float, float, int]`
    - `plan_leg(predictor, start_tick, sx, sy, tx, ty, stop_radius, drone_class, payload_w, max_steps=50, next_xy=None, recon_zones=()) -> tuple` (direct + 4 perpendicular/diagonal `R + 12` detour candidates with AABB fast-reject)

- [ ] **Step 1: Add failing tests to `tests/test_invariants.py`**
  - `test_world_predictor_engine_parity_surge_and_bounce`: 15-tick parity on `pub_02_gale_corridor` (wind shift + `wind(tau+1)` storm drift + 10-tick warning delay + wall bounce) matching `SimulationEngine` within `1e-2`.
  - `test_perimeter_aim_edge_clamp_inward_fallback`: Target near `(2.0, 500.0)` under `wind = (+20.0, 0.0)`; assert `0 <= cmd_x <= 1000` AND resulting `dist(nx, ny, target) <= 20.0`!
  - `test_crabbing_guard_heavy_in_storm_nfz`: `HEAVY` starting inside storm + active NFZ (`eff_speed = 6.05`) under `wind = (0, 21.27)` (`|W| = 7.45`); assert no `ValueError` and finite clamped `[0, 1000]` command.
  - `test_hazard_aware_rim_recovers_nfz_border_and_storm_hub` & `test_nfz_warning_detour_zero_hits`: Order `10u` inside an NFZ rim is reached with `0` NFZ hits; storm-clipped hub docks on storm-free rim; `WARNING` NFZ activating in 4 ticks is bypassed with `0` NFZ hits.

- [ ] **Step 2: Run tests to verify RED**
  Run: `py -m pytest tests/test_invariants.py -v`

- [ ] **Step 3: Implement `WorldPredictor` & `HazardRouter` in `bot.py` and verify GREEN**
  Run: `py -m pytest tests/test_invariants.py -v` and `py run.py --check --all`

- [ ] **Step 4: Commit**
  `git add bot.py tests/test_invariants.py && git commit -m "feat: add engine-parity WorldPredictor and hazard-aware HazardRouter"`

---

### Task 3: `SafetyShield` (Post-Deliver Weight + End-Game Hover) & Sequential `PreValidator`

**Files:**
- Modify: `bot.py` (add `SafetyShield` and `prevalidate_actions`)
- Modify: `tests/test_invariants.py` (add 5 safety/prevalidator invariant tests)

**Interfaces:**
- Consumes: `WorldPredictor`, `HazardRouter`
- Produces in `bot.py`:
  - `exact_cargo_weight(drone: dict, order_map: dict[str, dict]) -> float`
  - `class SafetyShield`:
    - `can_hover_survive(predictor, start_tick, max_ticks, x, y, battery, active_nfz_escape=True) -> bool` (full rollout across `start_tick .. max_ticks - 1`, `0` NFZ hits, `final_bat > 1.5`)
    - `enforce(predictor, state, drone, proposed_action, order_map, hub_map) -> dict` (fast-path skip when `battery > 1.8 * straight_rtb + 25` & clean straight RTB; post-`DELIVER` RTB uses `exact_cargo_weight - order["weight"]`; hub-radius `<= 24.995` `DELIVER` uses `0.0` drain; airborne `DELIVER` requires strictly `battery > deliver_drain + 0.01`; late-game hover survival when `tick >= max_ticks - 25`; outage-hub fallback when all hubs are out)
  - `prevalidate_actions(actions_by_drone: dict[str, dict], state: dict, ordered_drones: list[dict]) -> list[dict]` (iterates strictly in draft order `D01..D14`; enforces `<= 24.995` hub / `<= 19.995` deliver / exact cargo weight; only adds unloaded `oid` to `virtual_available[hub_id]` AFTER `D_earlier`'s `UNLOAD` passes!)

- [ ] **Step 1: Add failing tests to `tests/test_invariants.py`**
  - `test_prevalidator_rounding_and_exact_weight` (`dist = 19.999` rejected, `19.994` accepted; exact cargo sum catches 3-decimal rounding overflow; `debug_label <= 32` chars).
  - `test_safety_shield_post_deliver_weight_and_exact_zero` (`12 kg HEAVY` allowed to `DELIVER` when empty RTB survives even though loaded RTB would crash; airborne `battery == 0.30` blocked from exact-zero crash).
  - `test_end_of_horizon_hover_survival_and_storm_guard` (allows drop at tick `233` when storm-free hover survives to `239` with `> 1.5` bat; rejects hover if storm/NFZ crosses hover point).
  - `test_all_hubs_outage_docks_safely` & `test_prevalidator_drops_expired_cargo_refs`.
  - `test_same_tick_handoff_sequential_prevalidator` (if `D01_H` `UNLOAD` fails validation, `D08_S` `LOAD` on that order is safely converted so `invalid_actions == 0`; when `D01_H` `UNLOAD` passes, `D08_S` `LOAD` passes in 0 ticks).

- [ ] **Step 2: Run RED -> Implement in `bot.py` -> Run GREEN**
  Run: `py -m pytest tests/test_invariants.py -v` and `py run.py --check --all`

- [ ] **Step 3: Commit**
  `git add bot.py tests/test_invariants.py && git commit -m "feat: add SafetyShield (post-deliver RTB, end-game hover) and sequential PreValidator"`

---

### Task 4: Full-Budget Hedged `TopologyFleetDrafter` (`HEAVY -> RUNNER -> SCOUT`)

**Files:**
- Modify: `bot.py` (`draft_fleet` wired into `SkyFleetController.select_fleet`)
- Modify: `tests/test_invariants.py` (add drafter tests)

**Interfaces:**
- Consumes: `DRONE_SPECS`, `distance`
- Produces in `bot.py`: `draft_fleet(config: dict) -> list[dict] | None`

- [ ] **Step 1: Add failing tests to `tests/test_invariants.py`**
  - `test_drafter_extreme_budgets_low_pads_and_heavy_default`: Parametrize budgets `[80, 150, 230, 300, 340, 550, 1000, 1100, 1600]`, `max_fleet_size in [1, 4, 14]`, `charge_pads = [0, 1]` and `[1]`, and `default_fleet` with `4 HEAVY`:
    - Assert `validate_fleet_draft()` passes with `errors == []` and `type(draft) is list`.
    - Assert `budget >= 230` (`max_size >= 2`) includes `>= 1 HEAVY` and `>= 1 SCOUT`.
    - Assert on `1-pad` `1000`-budget map, unspent budget `< 80` (full free-battery budget spent using big-battery `HEAVY`/`RUNNER`!).
    - Assert `count(HEAVY) >= default_heavy` when affordable.
    - Assert strict `HEAVY -> RUNNER -> SCOUT` draft order and stateless `select_fleet` (`__init__ < 15 ms`).

- [ ] **Step 2: Run RED -> Implement `draft_fleet` in `bot.py` -> Run GREEN**
  Run: `py -m pytest tests/test_invariants.py -v` and `py run.py --check --all`

- [ ] **Step 3: Commit**
  `git add bot.py tests/test_invariants.py && git commit -m "feat: add full-budget default-hedged HEAVY->RUNNER->SCOUT fleet drafter"`

---

### Task 5: 2-Stage Funnel `CandidateGenerator` (1–2 Stop + `O(K)` 3rd-Stop, Perishable-First, Smart Recon)

**Files:**
- Modify: `bot.py` (add `CandidateGenerator` with per-tick `(hub_id, drone_class, target_key)` leg memoization)
- Modify: `tests/test_invariants.py` (add bundler & recon tests)

**Interfaces:**
- Consumes: `WorldPredictor`, `HazardRouter`
- Produces in `bot.py`:
  - `class CandidateGenerator`:
    - `prescore_and_rollout_hub(predictor, state, hub, drone_class, avail_orders, leg_cache) -> list[dict]` (Stage 1 `O(1)` pre-score -> Stage 2 exact memoized rollout on top `6–8` per `(hub_id, drone_class)` + `O(K)` greedy 3rd-stop append for `HEAVY`/`RUNNER`, perishables sequenced first!)
    - `generate_recon_tasks(predictor, state, initial_recons, drones) -> list[dict]` (smart recon timing: prefer scanning when receiving hub is powered & has `>= 1` capable drone within ~10 ticks; skip when `< 22` ticks remain)

- [ ] **Step 1: Add failing tests to `tests/test_invariants.py`**
  - `test_perishable_sequenced_first`: Perishable + non-perishable pair always puts perishable first.
  - `test_third_stop_append_and_two_stage_speed`: On a 100-order hub, 2-stage funnel + `O(K)` 3rd-stop append generates valid 3-stop `HEAVY` bundle `<= 16 kg` in `< 5 ms` without starving `SCOUT`s.

- [ ] **Step 2: Run RED -> Implement in `bot.py` -> Run GREEN**
  Run: `py -m pytest tests/test_invariants.py -v`

- [ ] **Step 3: Commit**
  `git add bot.py tests/test_invariants.py && git commit -m "feat: add 2-stage memoized 1-3 stop bundler and smart recon planner"`

---

### Task 6: Mid-Trip Pit-Stop Recharge & Multi-Hop BFS Stateless Monotone Relays

**Files:**
- Modify: `bot.py` (add `compute_hub_reachability`, `generate_pitstop_candidates`, `generate_relay_candidates`)
- Modify: `tests/test_invariants.py` (add pit-stop & multi-hop BFS relay test)

**Interfaces:**
- Consumes: `WorldPredictor`, `HazardRouter`
- Produces in `bot.py`:
  - `generate_pitstop_candidates(predictor, state, hub, drone_class, far_orders, leg_cache) -> list[dict]` (cargo-loaded `H_cur -> H_pit -> CHARGE k ticks -> drop -> H_ret`, accounting for exact perishable freshness decay during `k` charge ticks!)
  - `generate_relay_candidates(predictor, state, hub, drone_class, far_orders, drones, leg_cache) -> list[dict]` (multi-hop BFS hub reachability `<= 8` hubs; monotone `dist_bridge <= 0.62 * dist_cur` & `< dist_cur - 180`; Gate 1 range-impossible OR Gate 1b non-perishable when idle/soon-idle sprinter is at/near powered `H_bridge`; scored via explicit 2-leg `ScoreRate = 0.88 * (dRew + dEff) / (eff_t1 + eff_t2)`)

- [ ] **Step 1: Add failing test `test_multihop_bfs_relay_and_pitstop_recharge` to `tests/test_invariants.py`**
  - Verify `HEAVY` with `12 kg` on `pub_04` generates a valid cargo-loaded pit-stop at `H3` (`CHARGE` while loaded!).
  - Verify 3-island chain `H1(130,500) -> H2(500,500) -> H3(870,500) -> drop(960,500)` starts `H1 -> H2` via multi-hop BFS with positive 2-leg `ScoreRate`, and zero cycles on symmetric hubs.

- [ ] **Step 2: Run RED -> Implement in `bot.py` -> Run GREEN**
  Run: `py -m pytest tests/test_invariants.py -v`

- [ ] **Step 3: Commit**
  `git add bot.py tests/test_invariants.py && git commit -m "feat: add cargo-loaded pit-stop recharge and multi-hop BFS monotone relays"`

---

### Task 7: Projected-Final `Regret2Dispatcher`, Backlog Return Hub, 1-Pad Serialization & Fail-Safe

**Files:**
- Modify: `bot.py` (wire complete `SkyFleetController.__init__` and `decide`)
- Modify: `tests/test_invariants.py` (add 4 dispatcher & fail-safe tests)

**Interfaces:**
- Consumes: All internal modules from Tasks 2–6
- Produces in `bot.py`: Complete `SkyFleetController` passing all 11 maps with `0` crashes, `0` NFZ hits, `0` invalid actions.

- [ ] **Step 1: Add failing tests to `tests/test_invariants.py`**
  - `test_score_rate_critical_beats_standard_tick10`: At tick `10` (`delivered = 2`, `B = 35`), verify `4x CRITICAL` strictly beats close `1x STANDARD` under projected-final linearization + Bayesian `W_tot` (no `coverage_factor` phantom distortion!).
  - `test_regret2_protects_heavy_cargo`: `D01_H` takes `12 kg CRITICAL`, `D02_S` takes `2 kg CRITICAL`.
  - `test_one_pad_charge_serialization`: On a 1-pad hub with 2 docked low-battery drones (`30%`, `32%`), assert ONLY 1 emits `CHARGE` and the other emits docked `IDLE` (no ping-pong!).
  - `test_exception_fallback_survives`: Monkeypatch internal planner to raise `RuntimeError`; assert `decide()` returns valid plain `list[dict]` with `0` invalid actions.

- [ ] **Step 2: Run RED -> Implement full `Regret2Dispatcher` & `SkyFleetController` in `bot.py` -> Run GREEN**
  - Projected-final `dEff = 175 * 32 * r_hat / ((r_hat + 32)^2 * B_final) * (dU/r_hat - dB)`
  - Bayesian `W_tot = (60*48000 + t*W_extrap) / (60 + t) + 450 * unscanned_hidden`
  - Late-game `recharge_ticks -> 0` when `t_return >= max_ticks - 12`
  - Backlog-weighted recovery hub selection
  - 1-pad `CHARGE` serialization + blackout `WARNING` pre-charge (`>= 88%`)
  - Loop-free Regret-2 global matcher + `+8%` transit commitment hysteresis
  - `SafetyShield` + Sequential `D01..D14` `PreValidator` + `try/except Exception` fallback
  Run: `py -m pytest tests/test_invariants.py tests/eval_suite.py -v -s` and `py run.py --check --all`
  Expected: All invariant tests PASS; `py run.py --check --all` PASS; **`0` crashes, `0` NFZ hits, `0` invalid actions** across all 11 maps; `< 8,000 ms` CPU!

- [ ] **Step 3: Commit**
  `git add bot.py tests/test_invariants.py && git commit -m "feat: wire projected-final Regret2Dispatcher, 1-pad serialization, and fail-safe"`

---

### Task 8: Bounded Anti-Overfit Optimization Loop, Freeze & Video Replay Export

**Files:**
- Modify: `bot.py` (promoted winning single-hypothesis variants ONLY)
- Create: `<team_code>.py` (final verified copy)
- Create: `analysis/BENCHMARK_LEDGER.md`

- [ ] **Step 1: Run bounded single-hypothesis tuning (`<= 8` variants, stop by H3.5)**
  Log every variant in `analysis/BENCHMARK_LEDGER.md`. Promote ONLY if `crashes == nfz == invalid == 0` across all 11 maps, `py run.py --check --all` passes (`< 8,000 ms` CPU, `< 150 ms` max wall), and `0.70 * Synth_Final + 0.30 * Pub_Final` improves without regressing public `Min`.

- [ ] **Step 2: Freeze `<team_code>.py` & run full independent verification**
  Run:
  - `py -m pytest tests/test_invariants.py tests/eval_suite.py -v`
  - `py run.py --bot <team_code>.py --all --no-snapshots`
  - `py run.py --bot <team_code>.py --check --all`
  - `git diff skyfleet/ scenarios/ run.py` (must be empty!)

- [ ] **Step 3: Export Viewer v2 Compare-Mode replays for the 30% Explanatory Video**
  - `py run.py --bot <team_code>.py --scenario pub_04_frontier_relay --save-replay viewer/final_pub04.json`
  - `py run.py --bot <team_code>.py --scenario pub_03_cold_chain_surge --save-replay viewer/final_pub03.json`
  - `py run.py --bot <team_code>.py --scenario pub_01_valley_ops --save-replay viewer/final_pub01.json`

- [ ] **Step 4: Commit & push frozen submission**
  `git add bot.py <team_code>.py analysis/BENCHMARK_LEDGER.md && git commit -m "chore: freeze verified Decode the Storm controller and benchmark ledger"`
