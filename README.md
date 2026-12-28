# Four Of A Kind (`DD-2026-XYQ67J07`) — Autonomous Disaster-Response Fleet Controller

> **Decode the Storm (Engine 2.1.0)** · Single-File Deterministic Python Controller ([`DD-2026-XYQ67J07.py`](DD-2026-XYQ67J07.py)) · **Zero Crashes, Zero NFZ Violations, Zero Invalid Actions across 65+ Public & Unseen Stress Maps**

| Metric | Starter Baseline | **Four Of A Kind (`V12`)** | Delta |
| :--- | :---: | :---: | :---: |
| **Public Aggregate (`0.70*Avg + 0.30*Min`)** | `151.51` | **`617.04`** | **`+465.53`** |
| **Worst Public Map (`pub_04_frontier_relay`)** | `100.22` | **`589.10`** | **`+488.88`** |
| **Unseen Synthetic Suite (7 private-style maps)** | — | **`624.75`** (`Min 584.31`) | `0/0/0` safety |
| **Extended Stress & Holdout (54+ unseen maps)** | — | **`0` crashes · `0` NFZ · `0` invalid** | `100%` deterministic |
| **Runtime Envelope (`MaxCPU` / `MaxWall`)** | — | **`5.25 s` / `86.8 ms`** | `5.7x` under CPU cap |

---

## Live Gameplay Impressions (Viewer v2)

### Cold Chain Surge — `654.53 pts` (`0` crashes · `0` NFZ · `1/1` recon)
*Mid-run at tick `96 / 239` (`551.69 pts` live): managing simultaneous `H1 OUTAGE`, active `NFZ-1`, surging storm `S1`, and perishable cold-chain deadlines with `125/125` Safety.*

![Cold Chain Surge Live Gameplay](analysis/screenshots/gameplay_pub03_cold_chain.png)

### Frontier Relay — `589.10 pts` (Starter `100.22` → `+488.88 pts`, `0` crashes)
*Mid-run at tick `130 / 239` (`541.42 pts` live): coordinating cross-corridor multi-order relays and hazard detours around `S1 SURGE`, active `NFZ-1`, and `H3 OUTAGE`.*

![Frontier Relay Live Gameplay](analysis/screenshots/gameplay_pub04_frontier_relay.png)

---

## What Makes Our Controller Different

Most drone controllers rely on per-drone greedy dispatch, static battery thresholds, and fragile map assumptions. Our architecture was engineered from first principles to maximize **both average throughput and worst-map resilience** under unseen layouts, tight budgets, and stacked hazards:

1. **Connected-Component Exact Optimal Set-Packing Assignment**
   Instead of letting drones greedily race for the same high-reward order, we build the bipartite `(drone, mission-bundle)` conflict graph every tick, decompose it into disjoint connected components, and solve exact branch-and-bound set packing (`_bnb`) per component with deterministic tie-breaking. This prevents Heavy drones from wasting capacity on light local jobs and eliminates cross-drone starvation.
2. **Scale-Invariant Power-Law Valuation + Strict `CRITICAL` SLA Separation**
   Mission candidates are ranked by scale-invariant `net_pts / eff_ticks^0.90` with freshness-adjusted reward modeling and explicit `CRITICAL` priority separation. Because the objective does not depend on fleet-size-sensitive dual multipliers, it generalizes seamlessly from `3`-drone micro-budgets (`$300`) to `14`-drone high-density fleets without map-specific tuning.
3. **Engine-Exact Forward Physics (`WorldPredictor`) & Wind-Compensated Docking**
   Rather than trusting approximate heuristics, `WorldPredictor` mirrors the exact tick physics: wind-coupled storm drift (`+0.15 * wind`), smooth surge expansion ramps, `15`-tick NFZ/blackout warnings, exact segment-circle intersection, and wind-compensated perimeter docking (`clamp(Q - 0.35 * wind, 0, 1000)`).
4. **Delivery-Aware `SafetyShield` & Zero-Crash Guarantees**
   Every candidate move is gated by a full round-trip feasibility check (pickup + delivery + safe return to a powered hub). On top of normal routing, our shield explicitly handles rare failure modes that break typical bots:
   - **Active NFZ-on-Hub Evacuation:** safely evacuates docked or incoming drones if an active NFZ overlaps a hub.
   - **Emergency Storm-Detour Recovery:** switches to storm-avoiding escape paths on tight return margins when storms block direct return vectors.
   - **0-Pad Unpowered Hubs & Rotating Blackouts:** excludes unpowered hubs from routine charging/drafting while preserving them as emergency landing pads and preventing dock-charge deadlocks.
   - **45-Tick Late-Game Hover Safeguard:** protects fleet safety near tick `239` so drones never burn out mid-air chasing undeliverable late orders.
5. **Topology-Aware Fleet Drafting (`select_fleet`) & Zero-Tick Relay Ordering**
   At tick `0`, our drafter inspects budget, hub geometry, pad capacity, and recon zones to compose a balanced `HEAVY / RUNNER / SCOUT` mix (including a `3`-drone powered-hub spread for tight `$240–$339` budgets) and orders the fleet `HEAVY -> RUNNER -> SCOUT` so hub-to-hub `UNLOAD -> LOAD` relays complete in `0` ticks.
6. **Zero Overfitting & Provable Determinism**
   No hardcoded map IDs, coordinates, or hub names. Verified bit-for-bit identical across repeated runs, randomized `PYTHONHASHSEED`, renamed hub IDs, and `24` automated invariant tests.

---

## System Pipeline (Per Tick)

```text
State Observation
  └─▶ WorldPredictor (wind drift · storm surges · NFZ windows · hub blackouts)
        └─▶ Candidate Generator (corridor multi-stop bundles · relays · pit-stops · expire-aware recon)
              └─▶ Connected-Component Exact Set-Packing Solver (power-law ScoreRate + SLA separation)
                    └─▶ Hazard-Aware Waypoint Router (wind-compensated perimeter docking + storm/NFZ detours)
                          └─▶ Delivery-Aware SafetyShield (round-trip battery proof · NFZ evacuation · pad serialization)
                                └─▶ Validated Deterministic Actions
```

---

## Public Benchmark Breakdown (`V12`)

| Scenario | Score (`V12`) | Starter Baseline | Delta | Delivered | Recon | Crashes / NFZ / Invalid |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `pub_01_valley_ops` | **`637.04`** | `200.95` | `+436.09` | `90 / 145` | `0 / 0` | `0 / 0 / 0` |
| `pub_02_gale_corridor` | **`635.36`** | `176.90` | `+458.46` | `105 / 155` | `1 / 1` | `0 / 0 / 0` |
| `pub_03_cold_chain_surge` | **`654.53`** | `215.88` | `+438.65` | `107 / 160` | `1 / 1` | `0 / 0 / 0` |
| `pub_04_frontier_relay` | **`589.10`** | `100.22` | **`+488.88`** | `77 / 145` | `1 / 1` | `0 / 0 / 0` |
| **Public Final (`0.70*Avg + 0.30*Min`)** | **`617.04`** | `151.51` | **`+465.53`** | **`379 / 605`** | **`3 / 3`** | **`0 / 0 / 0`** |

---

## Quick Verification

```bash
# Official sandbox security, draft, runtime, and determinism check
py run.py --bot DD-2026-XYQ67J07.py --check --all

# Full score breakdown across all 4 public maps
py run.py --bot DD-2026-XYQ67J07.py --all --no-snapshots

# Run 24 safety/determinism invariants and 11-map generalization benchmark
py -m pytest tests/test_invariants.py -v
py tests/eval_suite.py --bot DD-2026-XYQ67J07.py
```

---

## Repository Guide

- [`DD-2026-XYQ67J07.py`](DD-2026-XYQ67J07.py) — Final frozen single-file submission (byte-identical to [`bot.py`](bot.py))
- [`analysis/BENCHMARK_LEDGER.md`](analysis/BENCHMARK_LEDGER.md) — Complete `V0`–`V12` experiment history, promoted gains, and rejected hypotheses
- [`analysis/ARCHITECTURE.md`](analysis/ARCHITECTURE.md) & [`analysis/EDGE_CASES.md`](analysis/EDGE_CASES.md) — Design specification and edge-case proofs
- [`tests/test_invariants.py`](tests/test_invariants.py) & [`tests/eval_suite.py`](tests/eval_suite.py) — Automated invariant suite and unseen synthetic benchmark harness
- `viewer/replays/` — Recorded Compare-Mode replays (`baseline_pub04.json` vs `final_pub01.json`..`final_pub04.json`)
- `skyfleet/`, `scenarios/`, `run.py`, `docs/` — Official unmodified engine, scenarios, runner, and reference documentation
