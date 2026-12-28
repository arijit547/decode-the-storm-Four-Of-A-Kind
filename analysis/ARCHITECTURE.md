# System Architecture & Design Document (v2) — Decode the Storm

> Produced via `brainstorming` + `hackathon-analyzer` + `search-first` + `council` + `karpathy-guidelines`, then hardened via adversarial verification (`receiving-code-review`) against `skyfleet/engine.py`, `skyfleet/scoring.py`, and `scenarios/pub_01..04.json`. This is the authoritative design spec for `docs/superpowers/plans/2026-12-28-decode-the-storm-controller.md`.

---

## 1. Intent, Goals, Non-Goals & Anti-Goals (`brainstorming`)
- **Intent:** Build a podium-caliber (Top 3) single-file Python `SkyFleetController` and companion 3–5 minute explanatory video for *Decode the Storm* (`60%` Private 7 unseen maps / `10%` Public 4 maps / `30%` Video; `0.70 * Avg + 0.30 * Min`).
- **Goals:**
  1. **Zero catastrophic failures:** `0` crashes, `0` active NFZ hits, `0` invalid actions, `0` timeouts/exceptions across all 4 public maps AND 7 unseen private maps (`fleet_safety == 125.0/125.0`).
  2. **High generalized composite score (`>= 750–850+` target):** Exact projected-final economic dispatch, `1–3` stop co-directional batching, hazard-aware wind-compensated perimeter docking, mid-trip cargo-loaded pit-stop charging, multi-hop stateless monotone relays, backlog-weighted return hubs, smart recon sweeps, and safe end-of-horizon hover survival.
  3. **Causal Replay Clarity:** Concise `debug_label` tags (`<= 32` chars) and clean deterministic decisions legible in Viewer v2 Presentation Mode (`V`) for the `30%` video.
- **Non-Goals:** Overfitting parameters to `pub_01..04`, multi-file architectures (forbidden), or global 240-tick MIP/MILP solvers (timeout cliff).
- **Anti-Goals:** Zeroing even 1 of 7 private maps (`-24.0%` of total competition score), or breaking the Hour-3.5 code freeze needed for the `30%` video.

---

## 2. `search-first` Preflight: Allowed Libraries & `skyfleet.helpers` Audit

| Utility / Need | Existing Built-in / Allowed Lib | Decision | Rationale |
| :--- | :--- | :--- | :--- |
| Distance & exact segment-circle tests | `skyfleet.helpers.distance`, `segment_intersects_circle`, `intersects_storm`, `intersects_nfz`, `in_storm`, `in_nfz` | **Adopt + AABB pre-filter** | Exact parity with `engine.py`; cheap AABB check (`\|x - cx\| <= R + 50`) skips distant hazards fast. |
| Constants & drone specs | `skyfleet.helpers.DRONE_SPECS`, `WIND_DRIFT_FACTOR`, `STORM_WIND_COUPLING`, `CHARGE_RATE_PER_TICK`, etc. | **Adopt as-is** | Single source of truth for Engine `2.1.0`. |
| Battery & ETA estimation | `skyfleet.helpers.estimate_battery`, `eta_ticks`, `reachable_hubs` | **Replace with `WorldPredictor` + `HazardRouter`** | Built-ins ignore wind drift, moving/surging storms, NFZ slowdowns, and blackouts. |
| Assignment / Matching | Stdlib `math`, `heapq`, `collections`, `itertools` (`scipy` unavailable) | **Build Custom (Regret-2)** | Loop-free $O(D \cdot M)$ matcher in ~35 lines, `< 0.2 ms/tick`, zero hang risk, `__slots__`/tuples for hot speed. |
| Runtime guard | `time` module is **BLOCKED** by `skyfleet/security.py` | **2-Stage Funnel + Memoization** | Analytical pre-score -> exact rollout on top `6–8` per `(hub_id, drone_class)` + per-tick `(hub_id, drone_class, order_id)` cache guarantees `< 8s` CPU AND `100%` cross-process determinism without `import time` or Scout starvation. |

---

## 3. Architecture Options Comparison & Four-Voice Council Verdict

| Dimension | Option A: Enhanced Greedy | Option B (Selected v2): Two-Stage Forward-Physics + 1–3 Stop Bundler + Regret-2 + Pit-Stop & Multi-Hop Stateless Relays | Option C: Global MILP / SA / MCTS |
| :--- | :--- | :--- | :--- |
| **Sandbox & Determinism** | High | **High** (stdlib only, no `import time`, `sorted(...)` sets, `__init__ < 15 ms`) | Low (no `scipy`; timeout / convergence risk) |
| **Time to MVP** | 45 min | **75 min MVP -> 3.5 hr hard freeze** (lean 2-file test suite) | > 4 hours (jeopardizes 30% video) |
| **Worst-Map Timeout/Crash Risk** | Medium-High (no relays, class starvation) | **Very Low** (`< 8s` CPU via 2-stage funnel + memoization; `SafetyShield` + `try/except`) | **Critical** (`> 2s` tick cliff = `-24%` composite) |
| **Expected Score Ceiling** | ~550–640 | **~780–900+** (full `125` safety, `65–85` `eff_raw`, late-game hover, pit-stop + relays) | Unreliable under 20-tick horizon uncertainty |
| **Video Demo Legibility (30%)** | Moderate | **Excellent** (causal `debug_label`s: `pit_chg_H3`, `nfz_rim`, `batch3_CRIT`, `end_hover`) | Poor (opaque search) |

### Four-Voice Council + Adversarial Review Synthesis
- **Council (`Architect`, `Skeptic`, `Pragmatist`, `Critic`):** Rejected Option C and unpruned $O(N^3)$ / epsilon-auction loops; aligned on loop-free Regret-2 assignment, `HEAVY -> RUNNER -> SCOUT` draft order, perishable-first sequencing, `try/except Exception` fail-safe, synthetic 7-map stress testing, and a hard **Hour-3.5 code freeze** for the 30% video.
- **Adversarial Verification Upgrades Integrated into v2:**
  1. Tightened `PreValidator` to `24.995` / `19.995` + exact unrounded cargo weight sum + sequential draft-order validation (matching 3-decimal observation rounding in `engine.py:693-695`).
  2. Fixed `WorldPredictor` to couple storms to `wind(tau + 1)` (`engine.py:1042-1043`), conditional wall-bounce sign flips, and stateful `first_warn_tick + 10` / ramp-down tracking.
  3. Replaced running `(U_t, B_t, D_t)` finite-difference with **projected-final efficiency linearization** + Bayesian-shrunk `W_tot` (eliminating early-game `+2.05 pt` `coverage_factor` distortion on junk `STANDARD` orders).
  4. Replaced global `MAX_ROLLOUT_EVALS = 240` with **2-stage funnel + per-`(hub, class)` memoization** (preventing Scout starvation AND keeping 205-order CPU `< 8s`).
  5. Added **Mid-Trip Cargo-Loaded Pit-Stop Recharge** (`engine.py:1007-1017`), **1-Pad `CHARGE` Serialization**, **Hazard-Aware Rim Aiming** (storm-clipped hubs + NFZ-border orders), **Backlog-Weighted Recovery Hub**, **`O(K)` 3rd-Stop Append**, **Multi-Hop Hub BFS Relays**, and **Storm/NFZ-Verified End-of-Horizon Hover Survival** (`ticks 215..239`).

---

## 4. Module Decomposition & Data Contracts (Single File `<team_code>.py`)

```mermaid
flowchart TD
    CFG["Tick-0 config (budget, hubs/pads, default_fleet, recon, biome)"] --> DRAFT["1. TopologyFleetDrafter\n(Full-budget spend, default_fleet heavy hedge, HEAVY->RUNNER->SCOUT)"]
    STATE["Tick-t state (drones, orders, wind_forecast, hazards)"] --> PRED["2. WorldPredictor\n(wind(tau+1) storms, conditional bounces, first_warn+10 surge, NFZ/blackout)"]
    PRED --> ROUTE["3. HazardRouter\n(Hazard-aware 19.2u/24.2u rim, clamped aim, guarded crabbing, 4-pt detour)"]
    ROUTE --> GEN["4. CandidateGenerator\n(2-stage funnel + memoization, 1-2 stop + O(K) 3rd-stop, pit-stop, BFS relay, smart recon)"]
    GEN --> DISP["5. Regret2Dispatcher\n(Projected-final ScoreRate, Bayesian W_tot, backlog return hub, 1-pad charge serialization)"]
    DISP --> SHIELD["6. SafetyShield & Sequential PreValidator\n(Post-deliver weight RTB, end-game hover, 24.995/19.995, D01..D14 order, try/except)"]
    SHIELD --> OUT["Plain list[dict] actions + causal debug_label"]
```

### Module 1: `TopologyFleetDrafter` (`select_fleet(self, config) -> list[dict] | None`)
- **Simple, Robust Geometry (No fragile Voronoi/MST):** Compute `P_total = sum(h["charge_pads"])`, `max_hub_dist` (max pairwise hub distance, `0.0` if 1 hub), hub centroid offset from `(500, 500)`, `has_recon = len(initial_recon_zones) > 0`, and `default_heavy = count(HEAVY in default_fleet)`.
- **Low-Budget Tiers & Free-Battery Budget Spend:**
  - Never leave `>= 80` credits unspent when `len(draft) < max_fleet_size`! Unused budget scores `0`, docked `IDLE` costs `0` battery/`0` safety, and every extra drone starts at tick 0 with a free full battery (`+85` to `+155` energy).
  - If `budget >= 230` and `max_fleet_size >= 2`: guarantee `>= 1 HEAVY` and `>= 1 SCOUT` (if `budget >= 340` and `max_fleet_size >= 3`, guarantee `>= 1 HEAVY, 1 RUNNER, 1 SCOUT`).
  - **Heavy-Map Hedge:** Enforce `min_heavy = max(topology_heavy, default_heavy)` whenever affordable (`150 * min_heavy <= budget - (80 if has_recon else 0)`).
  - **Low-Pad Strategy (`P_total <= 6`):** Shift target mix heavily toward big-battery `HEAVY` (`155` bat) and `RUNNER` (`115` bat) first, then spend any remaining credits (`>= 80`) up to `max_fleet_size` rather than wasting budget!
  - **Long-Range Strategy (`max_hub_dist > 480` or centroid offset `> 180` or `biome in ("mountain_frontier", "archipelago")`):** Favor `HEAVY`/`RUNNER` range + `2–3` `SCOUT`s for fast recon & eastern spokes.
- **Strict Draft Order:** Sort `HEAVY` -> `RUNNER` -> `SCOUT` (`D01_H..` before `RUNNER`/`SCOUT`) for 0-tick `UNLOAD -> LOAD`.
- **Safe Hub Placement:** Distribute proportionally to `max(1, h["charge_pads"])` (guards `0`-pad hubs!), placing `>= 1 SCOUT` at the hub closest to the earliest recon zone. Wrap in `try/except Exception: return None`.

### Module 2: `WorldPredictor` (Exact Engine `2.1.0` Parity)
- Keep persistent lightweight state on `SkyFleetController`: `first_warn_tick[storm_id]` and `prev_radius[storm_id]`.
- Precompute horizon arrays for `tau = t .. t + H` (`H = 55`) using compact tuples (`__slots__`):
  1. `wind_at(tau)`: exact `state["wind"]` + `wind_forecast` up to `t + 20`, holding last known vector beyond `+20`.
  2. `storms_at(tau)`: **step `tau -> tau + 1` using `wind_at(tau + 1)`** (`engine.py:1042-1043`!), bounce with exact conditional sign (`if nx < 0: nx = -nx; if vx < 0: vx = -vx`; `if nx > 1000: nx = 2000 - nx; if vx > 0: vx = -vx`). For radius: during `"WARNING"`, hold `base_radius` until `tau >= first_warn_tick + 10`, then ramp at `(target_r - base_r) / 5.0` per tick; during `"SURGE"`, if `obs_r < prev_r - 1e-3`, ramp *down* toward `base_radius` instead of up!
  3. `active_nfzs_at(tau)`: NFZs with `start_tick <= tau <= end_tick`.
  4. `hub_outage_at(hub_id, tau)`: True iff visible blackout covers `tau`.

### Module 3: `HazardRouter`
- **Hazard-Aware Rim Aiming (`aim_rim_point`):**
  - Sample candidate points around the `19.2 u` delivery rim (or `24.2 u` hub dock rim, `sensor_radius - 4.0` recon rim) biased toward `(start -> target -> next_xy)` and filter for points **outside active NFZs** (recovers NFZ-border orders like the `2` in `pub_01`) and **outside storms** (recovers storm-clipped hubs like `H2` across `103` ticks in `pub_01`, `57` in `pub_02`, `33` in `pub_04`!).
- **Wind-Compensated Aiming + Edge-Clamp Inward Fallback + Guarded Crabbing (`wind_compensated_cmd`):**
  - Arrival step (`hypot(Q - W - start) <= eff_speed`): compute `cmd = clamp(Q - W, 0.0, 1000.0)`, then forward-simulate exact `(nx, ny)`. If edge clamping pushes `dist(nx, ny, target) > stop_radius`, shift `Q` inward toward `(target.x, target.y)` center and re-clamp so arrival stays strictly inside `stop_radius`!
  - Cruise step (`hypot(Q - W - start) > eff_speed`): decompose wind `W` perpendicular to desired heading `h = unit(Q - start)` as `W_perp`; set `sin_a = max(-0.95, min(0.95, -W_perp / max(1e-6, eff_speed)))`, `cos_a = math.sqrt(1.0 - sin_a * sin_a)` (never `sqrt(negative)` even when `HEAVY` is inside storm+NFZ!), and clamp the crabbed `cmd = start + eff_speed * u_crab` to `[0.0, 1000.0]`.
- **4-Waypoint Offset Detours + AABB Fast-Reject (`plan_leg`):**
  - Roll out direct leg with AABB hazard check (`|x - cx| <= R + 50 and |y - cy| <= R + 50`) before `segment_intersects_circle`.
  - On first blocking active/imminent NFZ or storm `(cx, cy, R)`, evaluate **4 fixed perpendicular/diagonal offset waypoints** at radius `R + 12.0` (clamped to `[10.0, 990.0]`, handles starting inside a circle cleanly) and return best `(ok, ticks, battery, nfz_hits, end_x, end_y, first_cmd, swept_recons)`.

### Module 4: `CandidateGenerator` (Two-Stage Funnel + Memoization)
1. **Stage 1 (Fast `O(1)` Analytical Pre-Score):** At each hub `H` and each drone class `C`, quickly score all feasible `AVAILABLE` orders (`weight <= max_payload`) using straight-line wind-adjusted ETA, priority/freshness, and single-line hazard flag -> keep top `TOP_K = 10` single orders + top `16` co-directional 2-stop pairs (`dist <= 240` or cosine `>= 0.70`, **perishables sequenced FIRST**).
2. **Stage 2 (Memoized Exact Rollout on Top `6–8` per `(hub_id, drone_class)`):**
   - Memoize `plan_leg` within tick `t` by `(hub_id, drone_class, target_key)` so sibling drones at the same hub reuse identical leg rollouts!
   - **$O(K)$ Greedy 3rd-Stop Append (`HEAVY`/`RUNNER`):** For the top `2` rolled-out 2-stop bundles with remaining payload (`free_w >= 1.5`), scan remaining hub orders within `180 u` of stop 2 and test appending the single best non-SLA-breaking 3rd stop (`< 0.05 ms`, pushes `eff_raw` to `65–85+`).
   - **Mid-Trip Pit-Stop Recharge (`engine.py:1007-1017`):** When a direct delivery from `H_cur` to a far drop (`> 450 u`) fails battery check OR when a powered intermediate hub `H_pit` sits near the corridor (`dist(H_cur, H_pit) + dist(H_pit, drop) <= 1.25 * dist(H_cur, drop)`), evaluate flying `H_cur -> H_pit` **with cargo loaded**, charging `k` ticks at `H_pit` (accounting for exact perishable freshness decay during `k` ticks!), and delivering `H_pit -> drop -> H_ret`!
   - **Multi-Hop Stateless Monotone Relays (`H_cur -> H_bridge`):** Precompute hub-to-hub BFS reachability graph (`<= 8` hubs). Generate a `RELAY` task ONLY when:
     - `H_bridge` lies on a feasible multi-hop path to `o.drop` AND `dist(H_bridge, o.drop) <= 0.62 * dist(H_cur, o.drop)` and `< dist(H_cur, o.drop) - 180.0` (strictly acyclic!).
     - **Gate 1 (Range-Impossible Single-Hop & No Direct Pit-Stop for Lightest Class):** Or **Gate 1b (Opportunistic Trunk Relay):** Non-perishable batch of `1–3` orders ONLY when an idle/soon-idle capable sprinter (`idx > idx_trunk` or within `<= 6` ticks) is at/near powered `H_bridge`.
     - **Explicit Relay Objective:** Score the `RELAY` task using its **discounted 2-leg value**:
       $$\text{RelayRate} = 0.88 \cdot \frac{\Delta \text{RewardPts}(t_{\text{leg1}} + 1 + \text{eta}_{\text{leg2}}) + \Delta \text{EffPts}_{\text{2leg}}}{\text{eff\_ticks}_{\text{leg1}} + \text{eff\_ticks}_{\text{leg2}}}$$
   - **Smart Recon Sweeps:** Generate virtual `SCAN(rz)` tasks for active (or `<= 4` ticks pre-stage) unscanned recon zones with `max_ticks - tick >= 22`, weighting higher when the nearest/receiving hub is NOT in `"OUTAGE"` and has `>= 1` capable drone ready (maximizing `rel_deadline` utilization).

### Module 5: `Regret2Dispatcher` (Exact Projected-Final Economic Objective)
- **Projected-Final Linearization (Zero Early-Game Distortion):**
  - **Bayesian-Shrunk `W_tot`:** Anchor total map weighted reward as:
    $$\hat{W}_{\text{tot}} = \frac{60 \cdot 48000 + t \cdot W_{\text{rate\_extrap}}(t)}{60 + t} + 450 \cdot N_{\text{unscanned\_hidden}}$$
  - **Projected Efficiency Marginal Gain (No Phantom `coverage_factor` Spike!):**
    $$\Delta \text{Eff}_{\text{final}} = \frac{175 \cdot 32 \cdot \hat{r}}{(\hat{r} + 32)^2 \cdot \hat{B}_{\text{final}}} \cdot \left(\frac{\Delta U}{\hat{r}} - \Delta B\right)$$
    where $\hat{r} = \text{clamp}(U_t / \max(1, B_t), 35.0, 80.0)$ and $\hat{B}_{\text{final}}$ blends `3800 * (fleet_budget / 1000)` with `B_t * max_ticks / max(40, t)`. Only include a modest coverage boost if projected final deliveries `< 0.35 * est_total_orders`.
  - **End-of-Horizon `recharge_ticks -> 0`:** Compute `rem_after = max(0, max_ticks - 1 - t_return)`; set `recharge_ticks = 0.0` if `rem_after <= 12` else `(delta_bat / 9.0) * pad_pressure_mult * min(1.0, rem_after / 25.0)`.
  - **`ScoreRate`:** `(delta_reward_pts + delta_eff_pts) / max(1.0, flight_ticks + recharge_ticks)`, with deadline-rescue boost (`<= 1.25x`) for expiring on-time `CRITICAL`/`URGENT` orders and `+8%` hysteresis on committed empty transit.
- **Backlog-Weighted Recovery Hub:** Score reachable return hubs by `(powered_open_pad_bonus) + (waiting_class_value / (nearby_capable_drones + 1)) - return_cost_pts`, slashing empty ferry flights.
- **Loop-Free Regret-2 Matching:** Rank tasks by `best_rate + 0.5 * (best_rate - second_best_rate)` with deterministic `(-priority, task_id, drone_id)` tie-breaks.
- **1-Pad `CHARGE` Serialization & Blackout Pre-Charge:** At each powered hub, emit `CHARGE` for **at most `hub["charge_pads"]` drones** (preferring drones closest to launch-ready or carrying/assigned to urgent work, plus pre-charging to `>= 88%` when `power_status == "WARNING"` and `blackout_in <= 10`); emit docked `IDLE` (`0` drain) for surplus docked drones so 2 drones never ping-pong on a 1-pad hub!

### Module 6: `SafetyShield` & Sequential `PreValidator`
- **Fast-Path + 1-Step PNR Override (`SafetyShield.enforce`):**
  - **Fast-path:** If `battery > 1.8 * straight_rtb_bat + 25.0` AND no active/warning NFZ intersects the straight return segment, skip full multi-hub rollout (`< 0.01 ms`).
  - **Post-`DELIVER` Weight Subtraction:** When evaluating `DELIVER(oid)`, compute return battery using `exact_payload - order["weight"]` (`0.0` deliver drain if within `24.995 u` of any hub; strictly `battery > deliver_drain + 0.01` airborne).
  - **End-of-Horizon Hover Survival (`tick >= 215`):** If no hub RTB is needed to survive until tick `239`, allow finishing a profitable drop AND hovering in place ONLY when `WorldPredictor` verifies staying at `(end_x, end_y)` (or 1-step clear of any active/warning NFZ) across all remaining ticks `t_after_drop .. max_ticks - 1` incurs `0` NFZ hits and ends with `battery > 1.5` (accounting for `2.4x` storm hover drain if any storm crosses `(end_x, end_y)`!).
  - **Outage Fallback:** Prefer NFZ-free powered hubs -> NFZ-free outage hubs (dock `IDLE` at `0` drain) -> NFZ-crossing hub ONLY if every NFZ-free route crashes.
- **Sequential Draft-Order `PreValidator` (`D01 .. D14`):**
  - Validate actions in exact engine draft order; check `<= 24.995` (hub), `<= 19.995` (deliver), exact summed unrounded cargo weight `<= max_payload + 1e-6`, finite `[0, 1000]` coords, unique `drone_id`, `debug_label <= 32` chars.
  - Only insert unloaded `order_ids` into `virtual_available[hub_id]` *after* `D_earlier`'s `UNLOAD` passes `SafetyShield` AND `PreValidator`!
- **Top-Level Fail-Safe:** `decide()` wraps everything in `try: ... except Exception: return _safe_fallback(state)` guaranteeing a valid plain `list[dict]` on every tick.
