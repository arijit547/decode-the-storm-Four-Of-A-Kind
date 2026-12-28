# Evaluation Harness, Bounded Optimization Loop & Command Orchestration (v2)

> Produced via `eval-harness` + `agentic-engineering` + `benchmark-optimization-loop` + `loop-design-check` + `plan-orchestrate`, updated to the lean 2-file test suite (`tests/eval_suite.py` + `tests/test_invariants.py`) and cross-process `PYTHONHASHSEED` verification.

---

## 1. Eval-Driven Development Specification (`eval-harness`)

### Capability Evals (Must Pass Before Freeze)
```markdown
[CAPABILITY EVAL: decode-the-storm-v2]
Success Criteria (Code-Based Deterministic Graders):
  - [ ] CAP-01: Zero crashes across all 4 public + 7 synthetic unseen maps (`crashed_drones == 0`)
  - [ ] CAP-02: Zero active NFZ violations across all 11 maps (`nfz_violations == 0`)
  - [ ] CAP-03: Zero invalid actions across all 11 maps (`invalid_actions == 0`)
  - [ ] CAP-04: 100% recon zone scan rate on all viable recon zones (`pub_02`, `pub_03`, `pub_04`, `syn_04`)
  - [ ] CAP-05: Range-impossible orders delivered via pit-stop recharge / multi-hop BFS relays on `pub_04` & `syn_05_archipelago_relay`
  - [ ] CAP-06: Public aggregate (`0.7*Avg + 0.3*Min`) >= 750.0 (vs starter baseline 151.51) with `Min >= 680.0`
  - [ ] CAP-07: Synthetic 7-map unseen aggregate (`0.7*Avg + 0.3*Min`) >= 680.0 with `Min >= 580.0`
  - [ ] CAP-08: Every action carries a concise causal `debug_label` (<= 32 chars)
```

### Regression Evals (`pass^2 = 100%` Mandatory Gate After Every Task)
```markdown
[REGRESSION EVAL: sandbox-determinism-timing]
Baseline: starter bot.py (commit b1cb0b7, Public Final = 151.51)
Checks:
  - REG-01: `skyfleet.security.validate_bot_source()` returns `(True, [])`
  - REG-02: `py run.py --bot <file>.py --check --all` exits 0 (`pass^2 = 100%`) AND cross-process `PYTHONHASHSEED=1` vs `PYTHONHASHSEED=999` produces identical replay hashes
  - REG-03: Runtime safety buffer: `init_cpu < 500 ms` (2x `__init__`), `decide_cpu < 8,000 ms`, `max_tick_wall < 150 ms` on 205-order `syn_06`
  - REG-04: `git diff skyfleet/ scenarios/ run.py` == empty
  - REG-05: Renamed-hub & shifted-coordinate invariance passes in `tests/eval_suite.py`
```

### Lean 2-File Test Suite (`tests/eval_suite.py` + `tests/test_invariants.py`)
1. **`tests/eval_suite.py`** — 7 deterministic unseen-style synthetic maps:
   - `syn_01_tight_budget` (`550` cr, `2/2/1` pads, 150 orders)
   - `syn_02_heavy_cargo` (`1050` cr, 55% orders `> 7.5 kg`, 165 orders)
   - `syn_03_rotating_blackout` (`1000` cr, `2/1/1 = 4` pads, 3 sequential blackouts -> tests 1-pad `CHARGE` serialization)
   - `syn_04_multi_recon` (`1050` cr, 3 recon zones unlocking 18 hidden high-priority orders)
   - `syn_05_archipelago_relay` (`archipelago` biome, 3 islands `(130,500), (500,500), (870,500)`, multi-hop cross-island orders + bridge NFZ)
   - `syn_06_205_order_storm` (205 orders, 2 surging storms, 2 NFZs, `22 u/t` shifting gale -> worst-case CPU & 2-stage funnel stress test)
   - `syn_07_single_hub_gale` (1 central hub `(500, 500, 4 pads)` + full blackout `t=100..130` -> tests `len(hubs)==1` & all-hubs-outage safe docking)
2. **`tests/test_invariants.py`** — ~12 sharp unit tests pinning every P0/P1 engine cliff (`24.995/19.995` rounding, exact weight sum, edge-clamp inward aim, `HEAVY` storm+NFZ crabbing, `wind(tau+1)` storm parity + `first_warn+10`, hazard rim, post-deliver weight RTB, exact-zero airborne deliver, end-of-horizon hover survival, projected-final `ScoreRate` at tick 10, 1-pad `CHARGE` serialization, multi-hop BFS + pit-stop, sequential `D01..D14` handoff, exception fallback).

---

## 2. Bounded Optimization Loop & Anti-Goodhart Protocol (`benchmark-optimization-loop` + `loop-design-check`)

- **Primary Objective:** Maximize **Unseen Generalization Score** = `0.70 * Synthetic_Final + 0.30 * Public_Final` (`*_Final = 0.70 * Avg + 0.30 * Min`).
- **Hard Boundaries (any breach = automatic REJECT):**
  1. `crashes == 0`, `nfz_violations == 0`, `invalid_actions == 0` across ALL 11 maps.
  2. `py run.py --check --all` PASS + cross-process `PYTHONHASHSEED` parity + `decide_cpu < 8,000 ms` & `max_tick_wall < 150 ms`.
  3. Zero scenario-ID/coordinate/hub-ID hardcoding; zero test-file weakening.
  4. **Damping:** Max `8` single-hypothesis variants; stop at **Hour 3.5** or after `3` consecutive rejected variants; human flips final freeze switch.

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
| 1 | Build lean 7-map synthetic suite (`eval_suite.py`) & `test_invariants.py` | `impl`, `test` | `/orch-add-feature` | emitted |
| 2 | Implement `WorldPredictor` (`wind(tau+1)`, `first_warn+10`) & hazard-rim `HazardRouter` | `impl`, `test` | `/orch-add-feature` | emitted |
| 3 | Implement `SafetyShield` (post-deliver RTB, end-game hover) & sequential `PreValidator` | `impl`, `security` | `/orch-add-feature` | emitted |
| 4 | Implement full-budget default-hedged `HEAVY->RUNNER->SCOUT` drafter | `impl`, `test` | `/orch-add-feature` | emitted |
| 5 | Implement 2-stage memoized 1–3 stop bundler & smart recon planner | `impl`, `test` | `/orch-add-feature` | emitted |
| 6 | Implement cargo-loaded pit-stop recharge & multi-hop BFS monotone relays | `impl`, `test` | `/orch-add-feature` | emitted |
| 7 | Implement projected-final `Regret2Dispatcher`, 1-pad serialization & fail-safe | `impl`, `test` | `/orch-add-feature` | emitted |
| 8 | Bounded tuning audit, cross-process check, code review & video replay export | `review`, `test` | `/code-review` | **BLOCKED** — manual gate |

### Emitted Batch Execution Commands (Steps 1–7)
```bash
/orch-add-feature "[Plan: docs/superpowers/plans/2026-12-28-decode-the-storm-controller.md#step-1] Create tests/eval_suite.py (7 synthetic unseen maps + 11-map composite/timing/AST/PYTHONHASHSEED/renamed-hub runner) and tests/test_invariants.py; Acceptance: pytest runs baseline cleanly across all 11 maps; Out of scope: modifying bot.py or skyfleet/"

/orch-add-feature "[Plan: docs/superpowers/plans/2026-12-28-decode-the-storm-controller.md#step-2] Add WorldPredictor (wind(tau+1) storm drift, conditional bounce signs, stateful first_warn+10/ramp-down surges) and HazardRouter (hazard-aware 19.2u/24.2u rim, post-clamp inward fallback, guarded crabbing <=0.95, 4-pt R+12 detours, AABB pre-filter) in bot.py; Acceptance: 15-tick parity <=1e-2, corner clamp & HEAVY stall tests pass, 0 NFZ hits"

/orch-add-feature "[Plan: docs/superpowers/plans/2026-12-28-decode-the-storm-controller.md#step-3] Add SafetyShield (fast-path skip, post-deliver payload-weight RTB, hub-radius 0-drain deliver, airborne bat>drain+0.01, storm/NFZ-verified late hover survival) and sequential D01..D14 PreValidator (24.995/19.995, exact unrounded weight sum) in bot.py; Acceptance: all 5 safety/rounding/handoff invariant tests pass"

/orch-add-feature "[Plan: docs/superpowers/plans/2026-12-28-decode-the-storm-controller.md#step-4] Add stateless TopologyFleetDrafter (low-budget >=230 floor, max(topo,default) heavy floor, full-budget spend on low-pad maps via big batteries, 0-pad guard, HEAVY->RUNNER->SCOUT order, <15ms init) in bot.py; Acceptance: drafter tests pass across budgets 80..1600 and 1-pad/heavy defaults"

/orch-add-feature "[Plan: docs/superpowers/plans/2026-12-28-decode-the-storm-controller.md#step-5] Add 2-stage memoized CandidateGenerator (O(1) pre-score -> top 6-8 per (hub,class) exact rollout, perishable-first 1-2 stop + O(K) 3rd-stop append, smart recon timing) in bot.py; Acceptance: perishable-first and 100-order <5ms speed tests pass without Scout starvation"

/orch-add-feature "[Plan: docs/superpowers/plans/2026-12-28-decode-the-storm-controller.md#step-6] Add cargo-loaded mid-trip Pit-Stop Recharge and multi-hop BFS hub monotone relays (explicit 2-leg ScoreRate, Gate 1 range-impossible + idle-sprinter Gate 1b) in bot.py; Acceptance: pub_04 pit-stop and 3-island archipelago multi-hop relay tests pass with 0 cycles"

/orch-add-feature "[Plan: docs/superpowers/plans/2026-12-28-decode-the-storm-controller.md#step-7] Add projected-final Regret2Dispatcher (linearized dEff omitting early coverage_factor, Bayesian W_tot, late recharge_ticks->0, backlog-weighted return hub, 1-pad CHARGE serialization, try/except fallback) in bot.py; Acceptance: tick-10 CRITICAL>STANDARD, Regret-2, 1-pad, fallback tests and py run.py --check --all pass with 0 crashes/NFZ/invalid"
```

### Step 8 — Final Audit & Replay Export (Blocked — Manual Gate)
```text
BLOCKED — /code-review cannot carry plan scope; run manually after Step 7:
  1. py -m pytest tests/test_invariants.py tests/eval_suite.py -v -s
  2. py run.py --bot <team_code>.py --check --all
  3. git diff skyfleet/ scenarios/ run.py
  4. /code-review
```
