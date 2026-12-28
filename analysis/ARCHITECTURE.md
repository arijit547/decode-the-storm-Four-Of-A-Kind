# System Architecture & Design Document — Decode the Storm

> Produced via `brainstorming` + `hackathon-analyzer` + `search-first` + `council` + `karpathy-guidelines`. This is the authoritative design spec that `docs/superpowers/plans/2026-12-28-decode-the-storm-controller.md` implements.

---

## 1. Intent, Goals, Non-Goals & Anti-Goals (`brainstorming`)
- **Intent:** Build a podium-caliber (Top 3) single-file Python `SkyFleetController` and companion 3–5 minute explanatory video for *Decode the Storm* (60% Private 7 unseen maps / 10% Public 4 maps / 30% Video; `0.70 * Avg + 0.30 * Min`).
- **Goals:**
  1. **Zero catastrophic failures:** `0` crashes, `0` active NFZ hits, `0` invalid actions, `0` timeouts/exceptions across all 4 public maps AND 7 unseen private maps (`125.0/125.0` safety).
  2. **Strong generalized score (`>= 700–800+` target aggregate):** High on-time `CRITICAL`/`URGENT` delivery value + SLA + uncapped early bonus, high `eff_raw` via 1–2 stop batching & wind-compensated perimeter docking, `100%` recon sweeps, and seamless hub-to-hub relays where map range demands it.
  3. **Causal Replay Clarity:** Concise `debug_label` tags and clean deterministic decision mechanics that tell an unmistakable story in Viewer v2 Presentation Mode (`V`) for the 30% video.
- **Non-Goals:** Overfitting parameters to `pub_01..04`, building multi-file architectures (forbidden by rules), or solving exact global 240-tick MIP/MILP (prohibited by runtime limits & no external solvers).
- **Anti-Goals (What would make this a failure even if public score looks high):**
  - Zeroing a single unseen private map via timeout (`> 2s` tick / `> 30s` CPU), `DRAFT_INVALID`, or unhandled exception (destroys **24% of total composite score**).
  - Spending 4.5 hours tuning public maps (`10%` weight) and rushing the Explanatory Video (`30%` weight).

---

## 2. `search-first` Preflight: Allowed Libraries & `skyfleet.helpers` Audit

| Utility / Need | Existing Built-in / Allowed Lib | Decision | Rationale |
| :--- | :--- | :--- | :--- |
| Distance & exact segment-circle intersection | `skyfleet.helpers.distance`, `segment_intersects_circle`, `intersects_storm`, `intersects_nfz`, `in_storm`, `in_nfz` | **Adopt as-is** | Exact analytical parity with `skyfleet/engine.py`; zero code duplication. |
| Constants & drone specs | `skyfleet.helpers.DRONE_SPECS`, `WIND_DRIFT_FACTOR`, `STORM_WIND_COUPLING`, `CHARGE_RATE_PER_TICK`, etc. | **Adopt as-is** | Single source of truth matching Engine `2.1.0`. |
| Battery & ETA estimation | `skyfleet.helpers.estimate_battery`, `eta_ticks`, `reachable_hubs` | **Extend / Replace with `WorldPredictor`** | Built-ins explicitly ignore wind drift, moving/surging storms, NFZ slowdowns, and post-arrival hub blackouts (`API_REFERENCE.md`). Using them raw causes crashes in gales (`pub_02`) and blackout corridors (`pub_04`). |
| Assignment / Matching | Stdlib `heapq`, `math`, `itertools`, `dataclasses`, optional `numpy` (`scipy` NOT available) | **Build Custom (Regret-2)** | Pure-Python loop-free $O(D \cdot M)$ Regret-2 matcher needs ~35 lines, zero dependencies, `< 0.2 ms/tick`, and cannot hang. |
| Runtime guard | `time` module is **BLOCKED** by `skyfleet/security.py`! | **Build Deterministic Cap** | Fixed candidate & rollout count caps guarantee `< 10 ms/tick` AND 100% determinism (`--check`). |

---

## 3. Architecture Options Comparison (`hackathon-analyzer`)

| Dimension | Option A: Enhanced Greedy + Safety Filter | Option B (Selected): Scoped Forward-Physics + 1–2 Stop Bundler + Regret-2 Matcher + Stateless Gated Relays | Option C: Global Multi-Tick MILP / SA / MCTS |
| :--- | :--- | :--- | :--- |
| **Sandbox & Determinism Compliance** | High | **High** (stdlib only, deterministic caps, zero `import time`) | Medium-Low (no `scipy`/`ortools`; high risk of non-deterministic or slow convergence) |
| **Time to MVP (within 5-hr budget)** | 45 min | **90 min MVP -> 3.5 hr full freeze** | > 4 hours (risks missing video deadline) |
| **Technical & `Worst_Map` Timeout Risk** | Very Low CPU (`< 2 ms/tick`), but **high strategic risk** on `pub_04` / `archipelago` (no relays) and `HEAVY` starvation | **Low** (`< 8 ms/tick` bounded; `SafetyShield` + `try/except` fallback guarantees `0` crashes & `0` timeouts) | **Critical Risk** (`> 2s` single-tick cliff on 205-order maps zeroes 24% of total score!) |
| **Score Ceiling (Value, SLA, Eff, Safety, Early)** | ~550–640 (loses ~100–200 pts on relays, multi-stop `eff_raw`, and class allocation) | **~750–880+** (captures full `125` safety, `19.2u/24.2u` perimeter gain, 2-stop `eff_raw`, early recon, and bridge relays) | Theoretical high, practically crippled by 20-tick wind/order uncertainty & CPU limits |
| **Video Demo Legibility (30% weight)** | Moderate (looks reactive) | **Excellent** (clean causal `debug_label`s: tangent NFZ detours, pre-blackout charges, 0-tick `H->S` relays, 2-stop batches) | Poor (black-box search is hard to explain visually in 90 seconds) |

---

## 4. Four-Voice Decision Council (`council` Skill)

### Decision Question
*What controller architecture, tick-0 fleet-drafting strategy, and 5-hour development workflow maximize Final Round composite score (`60%` 7 unseen private maps + `10%` 4 public maps, `0.70*Avg + 0.30*Min`, + `30%` video)?*

- **Architect:** Proposed Option B — exact multi-tick forward physics rollout, 1–3 stop bundle & bridge-hub relay generation, global marginal-score assignment, and topology-aware tick-0 drafting to unify all scoring terms and eliminate crashes.
- **Skeptic:** Challenged unpruned 3-stop rollouts ($O(N^3)$) and hand-rolled epsilon-auction loops without `scipy` (risking the 24% `Worst_Map` timeout guillotine); warned that tick-0 drafting is blind to orders so public-map specialization overfits `10%` while risking `60%`; noted general relays rot perishables (`first_loaded_tick` never resets). Recommended deterministic greedy/marginal matcher, 1–2 stop bundles, relays strictly for range gaps, and a 3.5-hour code freeze.
- **Pragmatist:** Backed scoped Option B — 20-tick forward rollout, 1–2 stop bundler, pad-capped `~1.5x–1.8x` draft ordered feeder-before-sprinter for free 0-tick `UNLOAD->LOAD`, perishable-first sequencing, and legible causal replays to dominate the 30% video (3x Public weight).
- **Critic:** Highlighted the 24% composite loss from a single zeroed private map, blackout/pad starvation on low-pad maps, unforecast post-20-tick storm/headwind stalls, one-way draft-index handoffs (`unloader_idx < loader_idx`), and demanded `try/except Exception` fallback plus 205-order adversarial fuzz testing.

### Council Verdict (Bias-Checked Synthesis)
- **Consensus:** Reject Option C unconditionally; enforce zero-crash forward physics, pad-capped hedged tick-0 drafting, `HEAVY -> RUNNER -> SCOUT` draft ordering, perishable-first sequencing, `try/except Exception` fallback, adversarial synthetic fuzzing, and a hard Hour-3.5 code freeze for the 30% video.
- **Strongest Dissent Incorporated:** Both Skeptic and Critic changed the Architect's initial design in three concrete ways:
  1. Replaced iterative epsilon-auction + 3-stop $O(N^3)$ search with **loop-free $O(D \cdot M)$ Regret-2 Global Assignment** over **pruned 1–2 stop bundles** (`TOP_K = 12`, `MAX_PAIRS = 24`) — eliminating all timeout risk AND `import time` (which `skyfleet/security.py` blocks!).
  2. Replaced stateful inter-drone relays with **100% Stateless Monotone Gated Relays** using the engine's native `UNLOAD` (`status="AVAILABLE"`, `hub_id=H_bridge`) — impossible to strand cargo or cycle, and strictly forbidding optional relay of perishables.
  3. Added **blind tick-0 hedging floors** (`>= 1 HEAVY, >= 1 RUNNER, >= 1 SCOUT` whenever `budget >= 340`) instead of aggressive biome overfitting.
- **Recommendation:** Build **Scoped Deterministic Architecture B** with the 6 internal modules specified below.

---

## 5. Module Decomposition & Data Flow (Single File `<team_code>.py`)

```mermaid
flowchart TD
    CFG["config (Tick 0)"] --> DRAFT["1. TopologyFleetDrafter\n(Pad-capped, HEAVY->RUNNER->SCOUT)"]
    STATE["state (Tick t)"] --> PRED["2. WorldPredictor\n(Wind + Wind-Coupled Surging Storms + NFZ/Blackout Timelines)"]
    PRED --> ROUTE["3. HazardRouter\n(Wind-Compensated 19.2u/24.2u Perimeter Aim + Tangent NFZ/Storm Detours)"]
    ROUTE --> GEN["4. CandidateGenerator\n(1-2 Stop Bundles, Perishable-First, Recon Sweeps, Stateless Monotone Relays)"]
    GEN --> DISP["5. Regret2Dispatcher\n(Exact Scoring Marginal Rate / Eff-Tick, Hysteresis, Pad-Aware Charging)"]
    DISP --> SHIELD["6. SafetyShield & PreValidator\n(1-Step PNR Override, Zero-Invalid Check, try/except Fallback)"]
    SHIELD --> OUT["list[dict] Actions + debug_label"]
```

### Module Contracts (All Inside `<team_code>.py`)

#### Module 1: `TopologyFleetDrafter` (`select_fleet(self, config) -> list[dict] | None`)
- **Inputs:** `config["fleet_budget"]`, `config["max_fleet_size"]`, `config["hubs"]`, `config["initial_recon_zones"]`, `config["biome"]`.
- **Algorithm:**
  1. Compute `P_total = sum(h["charge_pads"])`, `P_surviving = P_total - max(h["charge_pads"])` (if `len(hubs) > 1` else `P_total`), and sample a `10 x 10` grid over `[50, 950]^2` to measure `D_90` (90th-percentile distance to nearest hub) and `D_mst` (max MST edge between hubs).
  2. Set `pad_cap = min(max_fleet_size, max(3, int(round(1.75 * P_total))))` (further tightened if `P_surviving <= 3`, e.g., `pub_03` `2/2/1` -> cap `9` drones so drones carry larger `115/155` batteries instead of `12` tiny Scouts queueing for `3` pads!).
  3. **Hedged Floors:** If `budget >= 340` and `pad_cap >= 3`, start with `[HEAVY, RUNNER, SCOUT]`.
  4. **Adaptive Mix Target:**
     - Long-range / relay topology (`D_90 > 380` or `D_mst > 420` or `biome in ("mountain_frontier", "archipelago")`): target ~`30% HEAVY / 45% RUNNER / 25% SCOUT` by budget.
     - Pad-constrained topology (`P_total <= 6`): target ~`28% HEAVY / 47% RUNNER / 25% SCOUT` (deeper batteries ride through blackouts).
     - Standard balanced topology: target ~`25% HEAVY / 45% RUNNER / 30% SCOUT`.
     - Fill remaining budget up to `pad_cap`, then greedily upgrade `SCOUT -> RUNNER` (`+30 cr`) or `RUNNER -> HEAVY` (`+40 cr`) to spend `>= 96%` of `fleet_budget` without violating `pad_cap`!
  5. **Strict Draft Order Invariant:** Sort list strictly `HEAVY`, then `RUNNER`, then `SCOUT` so `D01_H..` always execute BEFORE `RUNNER`/`SCOUT` for **0-tick `UNLOAD -> LOAD` handoffs**.
  6. **Hub Placement:** Distribute proportionally to `charge_pads` (tie-break by Voronoi coverage & proximity to `initial_recon_zones`, ensuring at least 1 `SCOUT` spawns nearest to any early recon zone!).
  7. **Fail-Safe:** Validate `1 <= len(draft) <= max_fleet_size` and `total_cost <= budget`; on any anomaly or exception, return `None`.

#### Module 2: `WorldPredictor`
- **State:** Precomputed horizon arrays for ticks `t .. t + H` (`H = 55`):
  - `wind_at(tau)`: exact `wind_schedule` from `state["wind"]` + `state["wind_forecast"]` (`<= t + 20`), holding last known wind beyond `+20`.
  - `storms_at(tau)`: exact step-by-step wind-coupled drift `(vx + 0.15 * wind.vx, vy + 0.15 * wind.vy)` with wall bounces on `[0, 1000]`; for any storm with `surge_status in ("WARNING", "SURGE")`, conservatively ramp `radius` toward `target_radius` at `(target_radius - base_radius) / 5.0` per tick.
  - `active_nfzs_at(tau)`: NFZs with `start_tick <= tau <= end_tick`.
  - `hub_outage_at(hub_id, tau)`: True iff visible blackout covers `tau`.

#### Module 3: `HazardRouter`
- **Wind-Compensated Perimeter Docking (`aim_step`):**
  - Given target circle `(tx, ty, R_stop)` (`R_stop = 19.2` for delivery, `24.2` for hub docking, `sensor_radius - 4.0` for recon sweep) and optional next waypoint `P_next`, pick aim point `Q` on the perimeter facing `start` (or midway toward `P_next` if `start` is close).
  - Compute `W = (0.35 * wind.vx, 0.35 * wind.vy)`.
  - If `hypot(Q - W - start) <= eff_speed`: command `cmd = clamp(Q - W, 0.0, 1000.0)` so the drone lands **at `Q` with zero wasted overshoot**, saving up to `43.4` units (~17% battery & 1–2 ticks) per round trip while `useful_work` credits full center-to-center distance!
  - Otherwise step along the wind-compensated heading toward `Q` (checking that the exact 1-step segment `(start -> nx, ny)` avoids all active NFZs).
- **Tangent Detour Waypoints (`simulate_leg` & `plan_leg`):**
  - First roll out direct leg `start -> target` tick-by-tick using `WorldPredictor`.
  - If any step intersects an active NFZ `(cx, cy, R)` (or intersects a storm), generate 2 geometric tangent bypass waypoints at radius `R + 10.0` (left & right perpendicular offsets, clamped to `[10, 990]`), roll out each bypass candidate, and return the best `(ticks, battery_used, nfz_hits, first_move_xy, end_xy, swept_recon_ids)` tuple.
  - **NFZ Policy:** Active NFZ hits incur an enormous virtual penalty (`-1000` utility) so NFZ-free detours ALWAYS win unless every NFZ-free route crashes!

#### Module 4: `CandidateGenerator`
For each hub `H` (capped deterministically at `TOP_K = 12` orders per hub, sorted by urgency/priority/value):
1. **1-Stop Deliveries:** `(H -> o1 -> best_recovery_hub)`.
2. **Pruned 2-Stop Bundles:** Up to `MAX_PAIRS = 24` pairs `(o1, o2)` with `w1 + w2 <= max_payload` and `dist(o1, o2) <= 240` (or cone angle `< 45 deg`). Evaluate both visit permutations; enforce **perishable-first ordering** whenever one order is perishable and one is not.
3. **Recon Sweep Tasks:** For each active (or activating within `<= 4` ticks) unscanned recon zone `rz` with `max_ticks - tick >= 22`, generate a virtual sweep task targeting `sensor_radius - 4.0` from `(rz.x, rz.y)` (plus piggyback credit on any normal delivery whose segment naturally sweeps `rz`).
4. **Stateless Monotone Gated Relay Tasks (`H_cur -> H_bridge`):**
   - Only generated when `len(hubs) >= 2` and `dist(H_bridge, o.drop) <= 0.62 * dist(H_cur, o.drop)` AND `dist(H_bridge, o.drop) < dist(H_cur, o.drop) - 180.0`.
   - **Gate 1 (Hard Range Necessity):** Direct `H_cur -> o.drop -> any_hub` fails safe battery check for the lightest weight-capable class, while 2-leg relay is feasible & within `expire_tick`.
   - **Gate 2 (Non-Perishable Trunk Batch):** `o` is non-perishable, `H_cur` has `>= 5` waiting orders, `H_bridge` is NOT in outage at arrival, and a `HEAVY`/`RUNNER` can batch `2..4` orders bound for `H_bridge` (`<= max_payload`) arriving before `deadline_tick - eta(H_bridge, o.drop) - 2`.
   - **Zero-Tick Handoff Awareness:** When an earlier-index drone executes `UNLOAD(H_bridge, oids)` on tick `t`, add `oids` to `virtual_available[H_bridge]` for later-index drones (`idx_loader > idx_unloader`) on tick `t`!

#### Module 5: `Regret2Dispatcher`
- **Exact Marginal ScoreRate Function (from `skyfleet/scoring.py`):**
  - Track running `U_est = useful_work_so_far`, `B_est = battery_used_so_far`, `D_est = delivered_count_so_far`, `W_tot = estimated_total_weighted` (bootstrapped at `42,000` and smoothly updated from observed spawn rate + hidden counts).
  - For each `(drone, task)` feasible rollout (`arrival_bat >= 4.0 + 0.25 * max(0, ticks - 20)` at a powered hub, or `>= 2.5` at a soon-restoring hub):
    - `delta_reward_pts`: exact `delivery_value (450)` + `ontime_sla (250)` + `early_bonus (+60)` using predicted `freshness(t_deliv)` and `on_time vs grace (0.5 * 450)` cliff!
    - `delta_eff_pts`: exact finite-difference delta in `175 * (U / (U + 32 * B)) * coverage_factor(D)`.
    - `deadline_rescue_boost`: modest multiplier (`1.0` to `1.25`) when an on-time `CRITICAL`/`URGENT` order has `< 8` ticks of SLA slack left before falling off the 68% cliff.
    - `effective_ticks = flight_ticks + (battery_used / 9.0) * pad_pressure_mult` (where `pad_pressure_mult = 1.0` normally, `1.35` when powered pads are scarce!).
    - `score_rate = (delta_reward_pts + delta_eff_pts) / max(1.0, effective_ticks)`.
- **Regret-2 Global Assignment (Loop-Free, $O(D \cdot M)$):**
  - Loaded drones execute their committed cargo delivery (dynamically re-optimizing stop order / NFZ detour / recovery hub each tick).
  - For free/unloaded drones & available tasks: iteratively pick the unassigned task with highest **Regret-2 priority** `best_rate + 0.5 * (best_rate - second_best_rate)` (so `> 7.5 kg` orders where only `HEAVY` has nonzero rate get assigned to `HEAVY` FIRST before `HEAVY` steals `SCOUT` orders!), breaking ties deterministically by `(-score_rate, task_id, drone_id)`.
  - Apply `+8%` hysteresis bonus to an empty drone's in-flight `seek_hub` / `scan_rz` commitment to eliminate mid-air oscillation.
- **Proactive Blackout & Pad-Aware Charging:**
  - If a hub shows `power_status == "WARNING"` (`blackout_in <= 10`) and a docked drone has `battery < 0.88 * max_battery`, prioritize `CHARGE` pre-fill before the blackout hits!
  - Track `charge_slots_used[hub_id]` per tick; if a hub's pads are full (`>= charge_pads`), prefer dispatching a moderately charged drone (`>= 50%` battery) on a short profitable delivery over sitting in `WAITING_PAD`, or route an airborne low-battery drone to an alternate powered hub with an open pad.

#### Module 6: `SafetyShield` & `PreValidator`
- **1-Step Point-of-No-Return (PNR) Check:** For every non-docked action proposed for drone `d`, simulate tick `t` -> `d_next`, then verify at least one hub is reachable from `d_next` at tick `t + 1` with `>= 2.5` battery (preferring NFZ-free + powered hubs; falling back to nearest outage hub before ever allowing a crash). If PNR would be breached, override with `rtb_shield` toward the safest hub!
- **Pre-Validator Gate:** Strictly verify every emitted dict matches `skyfleet/validator.py` + `engine.py` constraints (`type(actions) is list`, unique `drone_id`, finite `[0, 1000]` coords, exact `<= 25.0 - 1e-4` hub radius, `<= 20.0 - 1e-4` delivery radius, order in `AVAILABLE` at `hub_id` & fits `max_payload`, `debug_label <= 32` chars).
- **Top-Level Fail-Safe:** `decide()` wraps the entire planner in `try: ... except Exception:` falling back to a 20-line zero-crash `safe_fallback(state)` (deliver if within `20u`, charge if docked & powered & `< max_battery`, else move to nearest hub).
