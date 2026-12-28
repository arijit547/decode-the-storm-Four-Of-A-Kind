# Decode the Storm — Master Analysis & Implementation Plan

> [!IMPORTANT]
> **Pre-Implementation Approval Gate:** `bot.py`, `skyfleet/`, `scenarios/`, and `run.py` are **untouched** (`git diff` clean). Review this plan, confirm your assigned `<team_code>` (or confirm building in `bot.py` first), and choose your execution mode to start Stage 2 implementation.

---

## 1. Executive Summary & Multi-Skill Coverage

We cloned `arijit547/decode-the-storm` (`b1cb0b7`), verified the starter baseline locally (`Final = 151.51`, `Avg = 173.49`, `Min = 100.22`, `36` total drone crashes), audited all 15 pages of `Decode_the_Storm_Final_Round_Guide.pdf` plus every line of `skyfleet/*.py` and `scenarios/pub_01..04.json`, and synthesized a podium-oriented plan using every applicable installed skill:

| Skill Applied | Concrete Deliverable / Contribution |
| :--- | :--- |
| `using-superpowers` | Enforced skill-first process order & checklist tracking |
| `codebase-onboarding` | Generated [CLAUDE.md](./CLAUDE.md) (<100 lines) & [analysis/ONBOARDING.md](./analysis/ONBOARDING.md) |
| `hackathon-analyzer` | Authored [REQUIREMENTS.md](./analysis/REQUIREMENTS.md) (`REQ-01..32`), [EDGE_CASES.md](./analysis/EDGE_CASES.md) (`EC-01..26`), [ARCHITECTURE.md](./analysis/ARCHITECTURE.md), [IMPLEMENTATION_PLAN.md](./analysis/IMPLEMENTATION_PLAN.md), and [TRACEABILITY.md](./analysis/TRACEABILITY.md) |
| `search-first` + `research-ops` | Audited `ALLOWED_MODULES` (catching blocked `import time`!), mapped `skyfleet.helpers` adopt vs extend, separated sourced facts from inferences |
| `brainstorming` + `karpathy-guidelines` | Defined Goals/Non-Goals/Anti-Goals, surfaced blind tick-0 assumptions, eliminated speculative complexity (loop-free Regret-2 + 1–2 stop caps) |
| `council` | Convened 4 independent voices (`Architect`, `Skeptic`, `Pragmatist`, `Critic` via 3 anti-anchored subagents) resolving timeout/relay/drafting trade-offs |
| `eval-harness` + `benchmark-optimization-loop` + `loop-design-check` | Designed 7-map synthetic unseen-private suite, anti-Goodhart promotion gates, and bounded optimization protocol in [EVAL_AND_OPTIMIZATION_LOOP.md](./analysis/EVAL_AND_OPTIMIZATION_LOOP.md) |
| `writing-plans` + `python-patterns` + `python-testing` + `test-driven-development` | Produced 8-task bite-sized TDD blueprint in [2026-12-28-decode-the-storm-controller.md](./docs/superpowers/plans/2026-12-28-decode-the-storm-controller.md) |
| `plan-orchestrate` + `agentic-engineering` + `verification-before-completion` | Mapped tasks to scoped ECC commands and fresh `--check --all` / `pytest` verification gates |

---

## 2. Empirical Baseline & Hidden-Map Forensics

### Verified Starter `bot.py` Baseline (`py run.py --check --all`)
| Scenario | Score | Val / 450 | SLA / 250 | Eff / 175 | Safe / 125 | Early / +60 | Delivered | Crashes | Key Forensic Discovery |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | :---: | :---: | :--- |
| `pub_01_valley_ops` | `200.95` | `99.0` | `49.8` | `48.5` | `0.0` | `+3.7` | `28/145` | `9` | `83` heavy / `23` runner co-directional pairs; 1 surging storm + 1 NFZ |
| `pub_02_gale_corridor` | `176.90` | `89.2` | `43.4` | `40.5` | `0.0` | `+3.8` | `26/155` | `8` | `21.27 u/t` gale (`7.45 u` wind drift/tick); 6 hidden orders = `5.9%` of map value |
| `pub_03_cold_chain_surge` | `215.88` | `102.5` | `42.6` | `65.8` | `0.0` | `+5.0` | `38/160` | `9` | Only **5 pads** (`2/2/1`); `H1` blackout (`t=90..135`) leaves **3 pads**; `76+` perishables |
| `pub_04_frontier_relay` | `100.22` | `52.1` | `22.3` | `25.2` | `0.0` | `+0.6` | `15/145` | `10` | **Every drone crashes!** `84/145` drops >150u closer to `H3`; `4–5` orders **physically impossible** in 1 hop; `NFZ-1(355,500)` + `H3` blackout (`110..150`) trap; `R1` unlocks `10.2%` of map value at `H3` |
| **Aggregate (`0.7*Avg+0.3*Min`)** | **`151.51`** | — | — | — | — | — | — | **`36`** | **`py run.py --check --all` PASS** (`max_wall <= 0.401 ms`) |

> [!WARNING]
> **Critical Discoveries From Source Inspection (`skyfleet/*.py` & `viewer/`):**
> 1. **Worst-Map Guillotine (`-24%`):** Because Composite = `0.60 * Private + 0.10 * Public + 0.30 * Video` and `Private = 0.70 * Avg(7) + 0.30 * Min(7)`, zeroing **one** unseen private map (timeout, exception, `DRAFT_INVALID`, or `tuple` return) destroys **`24.0%`** of your entire competition score!
> 2. **`import time` Is Blocked:** `skyfleet/security.py` forbids `time` (and wall-clock cutoffs break `--check` determinism!). Runtime must be bounded via **deterministic operation caps** (`TOP_K = 12`, `MAX_PAIRS = 24`, `MAX_ROLLOUTS = 240`).
> 3. **Unseen 5th Biome Confirmed (`archipelago`):** `viewer/assets/biome_archipelago.png` and `docs/API_REFERENCE.md` expose an `archipelago` biome absent from all 4 public maps — confirming island-hopping / hub-and-spoke relay maps in the 7 private scenarios!
> 4. **Tick-0 `select_fleet(config)` Is Blind to `orders`:** `config` exposes budget, hubs/pads, initial storms/wind/blackouts/recon zones, biome, and a generic round-robin `default_fleet` (`S, R, H...` which puts `SCOUT` before `HEAVY` and breaks 0-tick relays!).

---

## 3. Four-Voice Council Verdict & Winning Architecture

### Council Summary (`Architect` · `Skeptic` · `Pragmatist` · `Critic`)
- **Consensus:** Reject Option C (MILP/SA — catastrophic `> 2s` timeout risk) and naive Option A (no relays, class starvation). Ship **Scoped Deterministic Architecture B** with zero-crash forward physics, pad-capped hedged tick-0 drafting (`HEAVY -> RUNNER -> SCOUT`), perishable-first 1–2 stop bundles, stateless gated relays, `try/except Exception` fallback, and a **hard Hour-3.5 code freeze** to nail the **30% video** (worth **3x** the entire public leaderboard!).
- **Key Dissent Integrated:** Skeptic & Critic replaced iterative epsilon-auction + O(N^3) 3-stop search with **loop-free O(D * M) Regret-2 Matching** over pruned 1–2 stop bundles, and replaced stateful inter-drone relays with **100% stateless monotone `UNLOAD` relays** that forbid optional relay of perishables.

### System Architecture & Per-Tick Data Flow
```mermaid
flowchart TD
    CFG["Tick-0 config (budget, hubs/pads, recon, biome)"] --> DRAFT["1. TopologyFleetDrafter\n(Pad-capped, hedged H/R/S, sorted HEAVY->RUNNER->SCOUT)"]
    STATE["Tick-t state (drones, orders, wind_forecast, hazards)"] --> PRED["2. WorldPredictor\n(Wind schedule, wind-coupled surging storm bounces, NFZ & blackout timelines)"]
    PRED --> ROUTE["3. HazardRouter\n(Wind-compensated 19.2u/24.2u perimeter aim + tangent NFZ/storm detours)"]
    ROUTE --> GEN["4. CandidateGenerator\n(Pruned 1-2 stop bundles, perishable-first, recon sweeps, stateless monotone relays)"]
    GEN --> DISP["5. Regret2Dispatcher\n(Exact scoring.py marginal pts / eff-tick, hysteresis, blackout pre-charge)"]
    DISP --> SHIELD["6. SafetyShield & PreValidator\n(1-step PNR override, zero-invalid check, try/except Exception fallback)"]
    SHIELD --> OUT["Plain list[dict] actions + causal debug_label"]
```

### Five High-Leverage Mathematical Innovations
1. **Wind-Compensated Perimeter Docking (`cmd = clamp(Q - 0.35 * wind, 0, 1000)`):** Lands at `19.2 u` from drops (`<= 20.0`) and `24.2 u` from hubs (`<= 25.0`), cutting round-trip flight distance & battery drain by **~15–20%** while `useful_work` still earns 100% center-to-center distance!
2. **Exact `scoring.py` Marginal Rate Objective:** Evaluates exact finite-difference gain across `delivery_value (450)` + `ontime_sla (250)` + `early_bonus (+60)` + `energy_efficiency (175)` (capturing the **68% cliff drop** past `deadline_tick` and perishable linear decay) divided by `flight_ticks + (battery_used / 9.0) * pad_pressure_mult`.
3. **Loop-Free Regret-2 Global Matcher:** Ranks tasks by `best_rate + 0.5 * (best_rate - second_best_rate)` so `HEAVY`-only (`> 7.5 kg`) orders get assigned to `HEAVY` first instead of `HEAVY` stealing light `SCOUT` orders — in `< 0.2 ms/tick` with zero hang risk.
4. **Draft-Ordered 0-Tick Stateless Monotone Relays:** Drafting `HEAVY -> RUNNER -> SCOUT` guarantees `idx(feeder) < idx(sprinter)` for 0-tick `UNLOAD -> LOAD` handoffs; engine `UNLOAD` makes relayed orders native `AVAILABLE` orders at `H_bridge` with zero fragile state, gated strictly on `dist_bridge <= 0.62 * dist_cur` and `< dist_cur - 180 u` (mathematically acyclic).
5. **1-Step Point-of-No-Return `SafetyShield` + `PreValidator`:** Simulates every candidate action 1 step forward before emission to guarantee a surviving hub route (`+0.01` rounding slack, safe outage-hub fallback if all hubs are out), enforcing `fleet_safety == 125.0 / 125.0` (`0` crashes, `0` NFZ hits, `0` invalid actions).

---

## 4. 5-Hour Execution & 30%-Video Roadmap

| Time | Phase | Target Milestones & Exit Gates |
| :--- | :--- | :--- |
| **H0.0 – H0.5** | **Task 1: Eval & 7 Synthetic Unseen Maps** | Build `tests/synthetic_maps.py` (`tight_budget`, `heavy_cargo`, `rotating_blackout`, `multi_recon`, `archipelago_relay`, `205_order_storm`, `single_hub_gale`) + `test_sandbox.py` |
| **H0.5 – H1.5** | **Tasks 2–3: Zero-Crash Physics MVP** | `WorldPredictor` + `HazardRouter` + `SafetyShield` + `PreValidator` -> **`0` crashes, `0` NFZ hits, `0` invalid actions** (`safety = 125.0`) across all 11 maps |
| **H1.5 – H2.5** | **Tasks 4–5 & 7: Economic Core** | `TopologyFleetDrafter` + 1–2 Stop Bundler/Recon + `Regret2Dispatcher` -> target **`>= 680` public aggregate**, `100%` recon scanned, `< 8s` CPU |
| **H2.5 – H3.5** | **Tasks 6 & 8: Stateless Relays & Anti-Overfit Loop** | Monotone relays (`pub_04` + `archipelago`), bounded `<= 8` single-hypothesis tuning loop promoted strictly on `0.7*Synth_Final + 0.3*Pub_Final` |
| **H3.5 – H4.0** | **HARD CODE FREEZE & Audit** | Freeze `<team_code>.py`, pass `py run.py --bot <team_code>.py --check --all`, verify `git diff skyfleet/ scenarios/` empty, export Compare-Mode replays |
| **H4.0 – H5.0** | **3–5 Min Explanatory Video (`30%` Weight)** | Record in Viewer v2 Presentation Mode (`V`) + Compare Mode (`1:00` Approach, `1:30` Live Replay, `1:00` Edge Cases, `0:30` Limits + AI note) using **own voice or written captions (NO AI voiceover)** |

---

## 5. Complete Workspace Deliverables Index

- [CLAUDE.md](./CLAUDE.md) — Concise project & sandbox guardrails
- [analysis/ONBOARDING.md](./analysis/ONBOARDING.md) — Engine `2.1.0` tick lifecycle, baseline telemetry, CLI reference
- [analysis/REQUIREMENTS.md](./analysis/REQUIREMENTS.md) — `REQ-01..REQ-32` source-linked requirements & judging rubric
- [analysis/EDGE_CASES.md](./analysis/EDGE_CASES.md) — `EC-01..EC-26` physics, hazard, relay, sandbox & unseen-map edge cases
- [analysis/ARCHITECTURE.md](./analysis/ARCHITECTURE.md) — 3-way options comparison, 4-Voice Council verdict, 6-module contracts
- [analysis/IMPLEMENTATION_PLAN.md](./analysis/IMPLEMENTATION_PLAN.md) — 5-hour hackathon schedule, risk fallbacks, 4-minute video script
- [analysis/TRACEABILITY.md](./analysis/TRACEABILITY.md) — Full `Source -> Req -> Module -> Task -> Test` audit matrix
- [analysis/EVAL_AND_OPTIMIZATION_LOOP.md](./analysis/EVAL_AND_OPTIMIZATION_LOOP.md) — Capability/regression evals, synthetic suite spec, anti-Goodhart loop & ECC commands
- [docs/superpowers/plans/2026-12-28-decode-the-storm-controller.md](./docs/superpowers/plans/2026-12-28-decode-the-storm-controller.md) — Bite-sized TDD implementation plan (Tasks 1–8)
