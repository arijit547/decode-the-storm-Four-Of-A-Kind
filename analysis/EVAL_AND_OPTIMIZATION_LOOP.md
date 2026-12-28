# Evaluation Harness, Bounded Optimization Loop & Command Orchestration

> Produced via `eval-harness` + `agentic-engineering` + `benchmark-optimization-loop` + `loop-design-check` + `plan-orchestrate`. Defines machine-decidable acceptance gates before coding begins and prevents overfitting to the 10% public maps at the expense of the 60% unseen private maps.

---

## 1. Eval-Driven Development Specification (`eval-harness`)

### Capability Evals (Must Pass Before Freeze)
```markdown
[CAPABILITY EVAL: decode-the-storm-v1]
Success Criteria (Code-Based Deterministic Graders):
  - [ ] CAP-01: Zero crashes across all 4 public + 7 synthetic unseen maps (`crashed_drones == 0`)
  - [ ] CAP-02: Zero active NFZ violations across all 11 maps (`nfz_violations == 0`)
  - [ ] CAP-03: Zero invalid actions across all 11 maps (`invalid_actions == 0`)
  - [ ] CAP-04: 100% recon zone scan rate on all viable recon zones (`pub_02`, `pub_03`, `pub_04`, `syn_04`)
  - [ ] CAP-05: Successful relay delivery of range-impossible orders on `pub_04_frontier_relay` & `syn_05_archipelago_relay`
  - [ ] CAP-06: Public aggregate (`0.7*Avg + 0.3*Min`) >= 720.0 (vs starter baseline 151.51) with `Min >= 650.0`
  - [ ] CAP-07: Synthetic 7-map unseen aggregate (`0.7*Avg + 0.3*Min`) >= 650.0 with `Min >= 550.0`
  - [ ] CAP-08: Every action carries a concise causal `debug_label` (<= 32 chars)
```

### Regression Evals (`pass^2 = 100%` Mandatory Gate After Every Task)
```markdown
[REGRESSION EVAL: sandbox-determinism-timing]
Baseline: starter bot.py (commit b1cb0b7, Final = 151.51)
Checks:
  - REG-01: `skyfleet.security.validate_bot_source()` returns `(True, [])`
  - REG-02: `py run.py --bot <file>.py --check --all` exits 0 with `[PASS] 100% deterministic across repeated runs.` (`pass^2 = 100%`)
  - REG-03: CPU & wall caps with >= 3.5x safety margin: `init_cpu < 1,000 ms`, `decide_cpu < 8,000 ms`, `max_tick_wall < 150 ms` (even on 205-order `syn_06`)
  - REG-04: `git diff skyfleet/ scenarios/ run.py` == empty (zero engine/scenario edits)
  - REG-05: Renamed-hub & shifted-coordinate invariance (`test_renamed_hubs_invariance` passes)
```

### Synthetic 7-Private-Map Adversarial Suite (`tests/synthetic_maps.py`)
Mirrors every unseen challenge warned of in PDF p. 12 & `viewer/assets/biome_archipelago.png`:
1. **`syn_01_tight_budget`:** Budget `550`, 3 hubs (`2/2/1` pads), 150 orders -> tests tight-budget hedging (`HEAVY/RUNNER/SCOUT` floors).
2. **`syn_02_heavy_cargo`:** Budget `1050`, 55% orders `> 7.5 kg` (`8–15 kg`), 165 orders -> tests `HEAVY` protection under Regret-2 & batching.
3. **`syn_03_rotating_blackout`:** Budget `1000`, 3 hubs (`2/1/1 = 4` total pads), 3 sequential rotating blackouts -> tests pad starvation & blackout pre-charging.
4. **`syn_04_multi_recon`:** Budget `1050`, 3 recon zones unlocking 18 hidden high-priority orders (`20%` of map value) -> tests multi-recon `SCOUT` scheduling.
5. **`syn_05_archipelago_relay`:** Biome `archipelago`, 3 island hubs `(130, 500)`, `(500, 500)`, `(870, 500)`, 160 orders with 45% cross-archipelago (`750–900u` range) + mid-bridge NFZ -> tests stateless monotone relays & 0-tick handoffs.
6. **`syn_06_205_order_storm`:** Peak `205` orders, 2 surging storms + 2 NFZs + `22 u/t` shifting gale -> worst-case CPU timing (`< 8,000 ms` total, `< 150 ms` max tick) and wind-compensation stress test.
7. **`syn_07_single_hub_gale`:** Single central hub `(500, 500, 4 pads)`, 145 orders, blackout `t=100..130` (all hubs out simultaneously!) -> tests `len(hubs) == 1` and all-hubs-outage safe docking (`EC-12`, `EC-22`).

---

## 2. Bounded Optimization Loop & Loop-Design Review (`benchmark-optimization-loop` + `loop-design-check`)

### Machine-Decidable Goal & Anti-Goodhart Boundary (`loop-design-check` Step 1)
- **Primary Objective:** Maximize **Unseen Generalization Score** = `0.70 * Synthetic_Final + 0.30 * Public_Final` (where each `*_Final = 0.70 * Avg + 0.30 * Min`).
- **Hard Boundaries (Anti-Goodhart — any violation = immediate REJECT):**
  1. `crashes == 0`, `nfz_violations == 0`, `invalid_actions == 0` across ALL 11 maps (`4` public + `7` synthetic).
  2. `py run.py --check --all` passes (`AST security`, `determinism`, `timing < 8,000 ms CPU / < 150 ms max tick`).
  3. **Zero public-only magic constants** (no scenario-ID checks, no hardcoded coordinates/hub IDs).
  4. **No test weakening or synthetic-map editing** during optimization.
  5. **Damping / Search Budget:** Maximum `8` single-hypothesis variants; stop immediately at **Hour 3.5** or after `3` consecutive rejected variants; human approves final freeze.

### Loop Governance Review Checklist (`loop-design-check` Five Failure Modes)
| Failure Mode | Status | Guardrail Installed |
| :--- | :---: | :--- |
| 1. Platitude goal -> spins forever | Mitigated | Exact scalar formula (`0.7*Syn_Final + 0.3*Pub_Final`) + 8-variant / H3.5 hard stop |
| 2. Self-judged "looks good" | Mitigated | Independent deterministic judge (`run.py --check --all` + `pytest`) |
| 3. Goodhart-gaming ("delete tests" / overfit public 10%) | Mitigated | Hard zero-crash/NFZ/invalid boundaries + synthetic 7-map primary metric + frozen tests |
| 4. Runtime ambiguity mid-loop | Mitigated | All architecture choices front-loaded and approved by user before Stage 2 |
| 5. Stale context/docs | Mitigated | `CLAUDE.md` (<100 lines) + single source of truth in `analysis/BENCHMARK_LEDGER.md` |

### Variant Ledger Format (`analysis/BENCHMARK_LEDGER.md`)
```text
Variant | Hypothesis | Public Final (Avg/Min) | Synth Final (Avg/Min) | Cr/NFZ/Inv | MaxCPU(ms) | Check? | Decision
v0-base | starter bot.py | 151.51 (173.49/100.22) | TBD | 36/0/0 | 31.2 | PASS | baseline
v1-mvp  | Task 2+3 rollout+shield | ... | ... | 0/0/0 | ... | PASS | promote
```

---

## 3. Ready-to-Paste ECC Command Orchestration (`plan-orchestrate`)

**Plan:** `docs/superpowers/plans/2026-12-28-decode-the-storm-controller.md`
**Steps:** `8` · **Scope:** `all` · **Emitted:** `7` · **Blocked (fail-closed manual gates):** `1`

| # | Title | Tags | Command | Status |
| :---: | :--- | :--- | :--- | :--- |
| 1 | Build synthetic 7-private-map generator & eval harness | `impl`, `test` | `/orch-add-feature` | emitted |
| 2 | Implement `WorldPredictor` & wind-compensated `HazardRouter` | `impl`, `test` | `/orch-add-feature` | emitted |
| 3 | Implement `SafetyShield` PNR override & `PreValidator` | `impl`, `security` | `/orch-add-feature` | emitted |
| 4 | Implement pad-capped `HEAVY->RUNNER->SCOUT` fleet drafter | `impl`, `test` | `/orch-add-feature` | emitted |
| 5 | Implement 1–2 stop bundler, perishable sequencer & recon planner | `impl`, `test` | `/orch-add-feature` | emitted |
| 6 | Implement stateless monotone relay generator & 0-tick handoff | `impl`, `test` | `/orch-add-feature` | emitted |
| 7 | Implement `Regret2Dispatcher` & run full regression test suite | `impl`, `test` | `/orch-add-feature` | emitted |
| 8 | Bounded tuning verification, AST review & video replay export | `review`, `test` | `/code-review` | **BLOCKED** — manual gate |

### Emitted Batch Execution Commands (Steps 1–7)
```bash
/orch-add-feature "[Plan: docs/superpowers/plans/2026-12-28-decode-the-storm-controller.md#step-1] Create tests/synthetic_maps.py (7 adversarial unseen maps: tight budget 550, heavy cargo, rotating blackouts, multi-recon, archipelago relay, 205-order storm, single-hub gale), tests/test_eval_harness.py, and tests/test_sandbox.py; Acceptance: pytest passes all 7 maps in SimulationEngine and records baseline scores; Out of scope: modifying bot.py or skyfleet/"

/orch-add-feature "[Plan: docs/superpowers/plans/2026-12-28-decode-the-storm-controller.md#step-2] Add WorldPredictor (wind schedule, wind-coupled surging storm bounces, NFZ/blackout timelines) and HazardRouter (wind-compensated 19.2u/24.2u perimeter docking clamped to [0,1000] and tangent NFZ/storm detours) inside bot.py with tests/test_physics_router.py; Acceptance: rollout matches engine within 1e-2, corner gale clamps cleanly, NFZ warning detours hit 0 NFZs, AST check passes"

/orch-add-feature "[Plan: docs/superpowers/plans/2026-12-28-decode-the-storm-controller.md#step-3] Add SafetyShield 1-step PNR override (with 0.01 rounding slack and all-hubs-outage safe docking) and PreValidator zero-invalid gate inside bot.py with tests/test_safety_shield.py; Acceptance: rounding cliff triggers emergency RTB, expired cargo refs dropped safely, all actions carry <=32 char debug_label, AST check passes"

/orch-add-feature "[Plan: docs/superpowers/plans/2026-12-28-decode-the-storm-controller.md#step-4] Add pure stateless TopologyFleetDrafter (pad-capped, hedged H/R/S floors, Voronoi D90 range check, strict HEAVY->RUNNER->SCOUT draft order) to SkyFleetController.select_fleet in bot.py with tests/test_drafter.py; Acceptance: valid drafts across budgets 80..1600 and 1..5 hubs, strict H->R->S ordering, <=9 drones on 5-pad pub_03"

/orch-add-feature "[Plan: docs/superpowers/plans/2026-12-28-decode-the-storm-controller.md#step-5] Add CandidateGenerator (pruned TOP_K=12 and MAX_PAIRS=24 1-2 stop co-directional bundles, perishable-first ordering, and early SCOUT recon sweep tasks) inside bot.py with tests/test_bundler.py; Acceptance: perishables sequenced first, 205-order hub pruning <2ms, active recon zones targeted at sensor_radius-4"

/orch-add-feature "[Plan: docs/superpowers/plans/2026-12-28-decode-the-storm-controller.md#step-6] Add stateless monotone RelayGenerator (dist_bridge<=0.62*dist_cur and <dist-180, Gate 1 range-infeasible, Gate 2 non-perishable trunk batch) and 0-tick UNLOAD->LOAD virtual availability inside bot.py with tests/test_relay.py; Acceptance: zero relay cycles, pub_04 and archipelago relay cleanly, same-tick H->S handoff incurs 0 invalid actions"

/orch-add-feature "[Plan: docs/superpowers/plans/2026-12-28-decode-the-storm-controller.md#step-7] Add Regret2Dispatcher (exact scoring.py marginal rate over flight+recharge ticks, blackout pre-charge, pad throttling, MAX_ROLLOUT_EVALS=240 cap, try/except Exception fallback) wiring SkyFleetController.decide in bot.py with tests/test_dispatcher.py; Acceptance: Regret-2 protects >7.5kg cargo, py run.py --check --all passes with 0 crashes/NFZ/invalid"
```

### Step 8 — Bounded Optimization Audit, Pre-Submission Check & Video Export (Blocked — Manual Gate)
```text
BLOCKED — /code-review cannot carry plan scope; run manually after Step 7:
  1. py -m pytest tests/ -v
  2. py run.py --bot <team_code>.py --check --all
  3. git diff skyfleet/ scenarios/ run.py
  4. /code-review
```
