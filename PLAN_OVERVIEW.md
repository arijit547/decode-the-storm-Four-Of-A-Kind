# Decode the Storm — Master Analysis & Implementation Plan (v2)

> [!IMPORTANT]
> **v2 Hardened Plan (Post-Adversarial Review):** All P0/P1 engine-parity, math, CPU-funnel, blind-draft, and relay fixes audited against `skyfleet/engine.py` & `scoring.py` are incorporated below. `bot.py`, `skyfleet/`, `scenarios/`, and `run.py` remain **100% untouched** (`git diff` clean) awaiting final go-ahead for Stage 2 coding.

---

## 1. Executive Summary & v2 Review Changelog

We cloned the starter kit (`b1cb0b7`), verified the starter baseline locally (`Final = 151.51`, `Avg = 173.49`, `Min = 100.22`, `36` crashes), completed a full multi-skill analysis (`hackathon-analyzer`, `codebase-onboarding`, `brainstorming`, `council`, `search-first`, `research-ops`, `karpathy-guidelines`, `eval-harness`, `benchmark-optimization-loop`, `loop-design-check`, `writing-plans`, `plan-orchestrate`, `receiving-code-review`), and hardened v1 with an independent line-by-line engine audit:

### Verified P0/P1 Fixes & High-ROI Upgrades Rolled Into v2
1. **`PreValidator` 3-Decimal Rounding (`engine.py:693-695,864`):** Tightened from `1e-4` to `<= 24.995` (hub) / `<= 19.995` (deliver), recomputing exact unrounded `payload_weight` from `state["orders"]` and validating sequentially in draft order `D01..D14` so same-tick `UNLOAD -> LOAD` never races.
2. **Wind Aiming & Hazard-Aware Rim (`engine.py:783-798`):** Added post-clamp arrival verification with inward center fallback near edges `[0, 1000]`, guarded crosswind crabbing (`clamp(W_perp/eff_speed, -0.95, 0.95)` preventing `HEAVY` storm+NFZ `sqrt(negative)`), storm-free `24.2u` hub rims (`H2` in storm `103t` `pub_01`, `57t` `pub_02`, `33t` `pub_04`), and NFZ-free `19.2u` delivery rims (recovers `2` NFZ-border orders in `pub_01`).
3. **`WorldPredictor` Exact Engine Parity (`engine.py:441-505,1042-1043`):** Fixed storm drift to couple with `wind(tau + 1)`, exact conditional wall-bounce sign checks, and stateful `first_warn_tick + 10` / ramp-down surge tracking.
4. **Projected-Final `ScoreRate` & Bayesian `W_tot`:** Replaced running `(U_t, B_t, D_t)` finite-difference (which caused a `+2.05 pt` early-game `coverage_factor` bias toward junk `STANDARD` orders) with exact projected-final efficiency linearization `175 * 32 * r_hat / ((r_hat + 32)^2 * B_final) * (dU/r_hat - dB)`, Bayesian-shrunk `W_tot` (prior `48,000`, weight `60` ticks + observed rate + `450 * unscanned_hidden`), late-game `recharge_ticks -> 0`, and an explicit 2-leg Relay `ScoreRate`.
5. **2-Stage Funnel + Memoization (No Scout Starvation, `< 8s` CPU):** Replaced global `MAX_ROLLOUT_EVALS = 240` with fast `O(1)` analytical pre-score -> exact rollout on top `6–8` per `(hub_id, drone_class)` + per-tick `(hub_id, drone_class, oid)` memoization + AABB hazard fast-reject + `SafetyShield` fast-path + `__init__ < 15 ms` + cross-process `PYTHONHASHSEED` safety.
6. **Full-Budget Hedged Draft + 1-Pad Serialization (`engine.py:1027`):** Spend full budget (`< 80` unspent) on low-pad maps via big-battery `HEAVY`/`RUNNER` (free tick-0 energy!), enforce low-budget `230..339` floor, blend `max(topo_heavy, default_fleet_heavy)`, guard `0`-pad hubs, and emit `CHARGE` for `<= charge_pads` drones per hub to kill 1-pad ping-pong.
7. **Five High-ROI Upgrades (+80 to +160 pts Est.) + Lean 2-File Tests:**
   - **Cargo-Loaded Mid-Trip Pit-Stop Recharge** (`engine.py:1007-1017` allows `CHARGE` while loaded, with exact perishable freshness scoring) + **Multi-Hop Hub BFS Relays** (`<= 8` hubs)
   - **Storm/NFZ-Verified End-of-Horizon Hover Survival** (`ticks 215..239`, unlocking late drops without dead RTB battery burn)
   - **Post-`DELIVER` Weight Subtraction** (`payload - order.weight`) + free hub-radius `0.0` drain + strict `battery > deliver_drain + 0.01` airborne
   - **Backlog-Weighted Recovery Hub** + **`O(K)` Greedy 3rd-Stop Append** + **Smart Recon Timing**
   - Collapsed 9 pytest files into **2 lean files** (`tests/eval_suite.py` + `tests/test_invariants.py`), saving ~60 minutes for tuning and the 30% video.

---

## 2. Empirical Baseline & Hidden-Map Forensics

| Scenario | Score | Val / 450 | SLA / 250 | Eff / 175 | Safe / 125 | Early / +60 | Delivered | Crashes | Key Forensic Signal |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | :---: | :---: | :--- |
| `pub_01_valley_ops` | `200.95` | `99.0` | `49.8` | `48.5` | `0.0` | `+3.7` | `28/145` | `9` | `H2` in storm `103` ticks; `2` NFZ-rim salvageable orders; `83` heavy pairs |
| `pub_02_gale_corridor` | `176.90` | `89.2` | `43.4` | `40.5` | `0.0` | `+3.8` | `26/155` | `8` | `21.27 u/t` gale (`7.45 u` drift); `H2` in storm `57` ticks; 6 hidden (`5.9%`) |
| `pub_03_cold_chain_surge` | `215.88` | `102.5` | `42.6` | `65.8` | `0.0` | `+5.0` | `38/160` | `9` | **5 pads** (`2/2/1`); `H1` blackout (`90..135`) leaves **3 pads**; `76+` perishables |
| `pub_04_frontier_relay` | `100.22` | `52.1` | `22.3` | `25.2` | `0.0` | `+0.6` | `15/145` | `10` | **All 10 crash!** `84/145` drops >150u closer to `H3`; `4–5` impossible in 1 hop; `NFZ-1` + `H3` blackout trap; `R1` = `10.2%` at `H3` |
| **Aggregate (`0.7*Avg+0.3*Min`)** | **`151.51`** | — | — | — | — | — | — | **`36`** | **`py run.py --check --all` PASS** (`max_wall <= 0.401 ms`) |

> [!WARNING]
> **Key Structural Rules:**
> - **Worst-Map Guillotine (`-24%`):** Zeroing 1 of 7 unseen private maps costs `0.60 * (0.70/7 + 0.30) = 24.0%` of the entire competition score.
> - **`import time` & `eval`/`open` Blocked:** Use 2-stage pruning + memoization (never `import time`, never name variables `open`/`eval`).
> - **Unseen 5th Biome (`archipelago`):** Confirmed in `viewer/assets/biome_archipelago.png` & `docs/API_REFERENCE.md` -> multi-hop BFS relays + pit-stop recharge directly target it.

---

## 3. System Architecture (v2) & Per-Tick Data Flow

```mermaid
flowchart TD
    CFG["Tick-0 config (budget, hubs/pads, default_fleet, recon, biome)"] --> DRAFT["1. TopologyFleetDrafter\n(Full-budget spend, default_fleet heavy hedge, HEAVY->RUNNER->SCOUT)"]
    STATE["Tick-t state (drones, orders, wind_forecast, hazards)"] --> PRED["2. WorldPredictor\n(wind(tau+1) storms, conditional bounces, first_warn+10 surge, NFZ/blackout)"]
    PRED --> ROUTE["3. HazardRouter\n(Hazard-aware 19.2u/24.2u rim, clamped aim, guarded crabbing, 4-pt detour)"]
    ROUTE --> GEN["4. CandidateGenerator\n(2-stage funnel + memoization, 1-3 stop, pit-stop, BFS relay, smart recon)"]
    GEN --> DISP["5. Regret2Dispatcher\n(Projected-final ScoreRate, Bayesian W_tot, backlog return hub, 1-pad charge serialization)"]
    DISP --> SHIELD["6. SafetyShield & Sequential PreValidator\n(Post-deliver weight RTB, end-game hover, 24.995/19.995, D01..D14 order, try/except)"]
    SHIELD --> OUT["Plain list[dict] actions + causal debug_label"]
```

---

## 4. 5-Hour Execution & 30%-Video Roadmap

| Time | Phase | Target Milestones & Exit Gates |
| :--- | :--- | :--- |
| **H0.0 – H0.4** | **Task 1: Lean 2-File Eval & 7 Unseen Maps** | `tests/eval_suite.py` (7 synthetic maps + 11-map AST/timing/`PYTHONHASHSEED` runner) + `tests/test_invariants.py` |
| **H0.4 – H1.3** | **Tasks 2–3: Zero-Crash Physics MVP** | `WorldPredictor` + `HazardRouter` + `SafetyShield` + Sequential `PreValidator` -> **`0` crashes, `0` NFZ, `0` invalid** (`safety = 125.0`) across 11 maps |
| **H1.3 – H2.3** | **Tasks 4–5 & 7: Economic Core** | Full-budget `TopologyFleetDrafter`, 2-stage 1–3 stop bundler, projected-final `Regret2Dispatcher`, backlog return hub, 1-pad serialization, smart recon -> **`>= 720` public aggregate** |
| **H2.3 – H3.5** | **Tasks 6 & 8: Pit-Stop, Multi-Hop Relays & Tuning** | Cargo-loaded pit-stop recharge + multi-hop BFS relays (`pub_04` + `archipelago`), bounded `<= 8` tuning loop gated on `0.7*Synth_Final + 0.3*Pub_Final` |
| **H3.5 – H4.0** | **HARD CODE FREEZE & Audit** | Freeze `<team_code>.py`, pass `py run.py --bot <team_code>.py --check --all`, export Compare-Mode replays |
| **H4.0 – H5.0** | **3–5 Min Explanatory Video (`30%` Weight)** | Viewer v2 Presentation Mode (`V`) + Compare Mode (`1:00` Approach, `1:30` Live Replay, `1:00` Edge Cases, `0:30` Limits + AI disclosure) — **own voice or written captions ONLY (no AI voiceover)** |

---

## 5. Complete Workspace Deliverables Index

- [CLAUDE.md](./CLAUDE.md) — Concise project & sandbox guardrails
- [analysis/ONBOARDING.md](./analysis/ONBOARDING.md) — Engine `2.1.0` tick lifecycle, baseline telemetry, CLI reference
- [analysis/REQUIREMENTS.md](./analysis/REQUIREMENTS.md) — `REQ-01..REQ-32` source-linked v2 requirements & exact line citations
- [analysis/EDGE_CASES.md](./analysis/EDGE_CASES.md) — `EC-01..EC-26` hardened edge cases & invariant tests
- [analysis/ARCHITECTURE.md](./analysis/ARCHITECTURE.md) — 3-way options comparison, Council + adversarial review verdict, 6-module v2 contracts
- [analysis/IMPLEMENTATION_PLAN.md](./analysis/IMPLEMENTATION_PLAN.md) — 5-hour hackathon schedule, risk fallbacks, 4-minute video script
- [analysis/TRACEABILITY.md](./analysis/TRACEABILITY.md) — Full `Source -> Req -> Module -> Task -> Test` audit matrix
- [analysis/EVAL_AND_OPTIMIZATION_LOOP.md](./analysis/EVAL_AND_OPTIMIZATION_LOOP.md) — Capability/regression evals, lean 2-file synthetic suite, anti-Goodhart loop & ECC commands
- [docs/superpowers/plans/2026-12-28-decode-the-storm-controller.md](./docs/superpowers/plans/2026-12-28-decode-the-storm-controller.md) — Execution-ready v2 TDD implementation plan (Tasks 1–8)
