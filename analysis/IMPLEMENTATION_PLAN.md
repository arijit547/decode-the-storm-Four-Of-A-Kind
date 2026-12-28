# Phased Implementation Plan & 5-Hour Hackathon Schedule (v2) — Decode the Storm

> Produced via `hackathon-analyzer` + `agentic-engineering` + `karpathy-guidelines` and streamlined after adversarial review (collapsing 9 test files into 2 lean files to save ~60 minutes for tuning and the 30% Explanatory Video).

---

## 1. Master 5-Hour Timeline

| Window | Phase | Primary Deliverable | Exit Criterion (Machine-Verifiable) |
| :--- | :--- | :--- | :--- |
| **H0.0 – H0.4** | **Phase 0: Lean Eval & 7-Map Unseen Suite** | `tests/eval_suite.py` (7 synthetic private-style maps + 11-map composite/timing/AST/determinism runner) + `tests/test_invariants.py` | `py -m pytest tests/eval_suite.py -v -s` runs baseline across 4 public + 7 synthetic maps and prints exact `0.7*Avg + 0.3*Min` baseline. |
| **H0.4 – H1.3** | **Phase 1: Zero-Crash Physics MVP (`WorldPredictor` + `HazardRouter` + `SafetyShield` + `PreValidator`)** | Exact `wind(tau+1)` storm/surge parity, hazard-aware `19.2u/24.2u` rim aiming with edge-clamp fallback & guarded crabbing, 4-pt detours, post-deliver weight RTB, end-game hover survival, sequential `24.995/19.995` `PreValidator` | `py -m pytest tests/test_invariants.py` PASS; `py run.py --check --all` PASS; **`0` crashes, `0` NFZ hits, `0` invalid actions** (`safety == 125.0`) across all 11 maps; public aggregate `>= 520`. |
| **H1.3 – H2.3** | **Phase 2: Economic Core (`CandidateGenerator` + `Regret2Dispatcher` + `TopologyFleetDrafter`)** | 2-stage funnel + `(hub, class, oid)` memoization, 1–2 stop perishable-first bundles + `O(K)` 3rd-stop append, projected-final `ScoreRate` + Bayesian `W_tot` + late `recharge_ticks -> 0`, backlog-weighted return hubs, 1-pad `CHARGE` serialization, full-budget `HEAVY->RUNNER->SCOUT` drafter, smart recon timing | `py run.py --check --all` PASS; `100%` recon scanned; `eff_raw >= 55`; public aggregate `>= 720` (`Min >= 620`), `total_cpu < 8,000 ms`, `max_tick_wall < 150 ms`. |
| **H2.3 – H3.5** | **Phase 3: Long-Range Generalizers (Pit-Stop Recharge + Multi-Hop BFS Relays) & Bounded Tuning** | Cargo-loaded mid-trip pit-stop `CHARGE` (`engine.py:1007`), multi-hop hub BFS monotone relays with explicit 2-leg `ScoreRate`, and bounded `<= 8` single-hypothesis tuning loop promoted strictly on `0.7*Synth_Final + 0.3*Pub_Final` | `py run.py --check --all` PASS; `pub_04` & `syn_05_archipelago_relay` deliver range-impossible orders with `0` crashes/NFZ/invalid; public + synthetic aggregate maximized, `< 8s` CPU. |
| **H3.5 – H4.0** | **Phase 4: HARD CODE FREEZE & Final Submission Audit** | Frozen `<team_code>.py`, full adversarial fuzz + cross-process `PYTHONHASHSEED` determinism check + code review, Compare-Mode replays exported (`viewer/baseline_*.json` vs `viewer/final_*.json`) | `py run.py --bot <team_code>.py --check --all` exits `0`; `git diff skyfleet/ scenarios/ run.py` empty; `pass^2 = 100%` determinism. |
| **H4.0 – H5.0** | **Phase 5: Explanatory Video Production & Upload (`30%` Weight)** | 3–5 minute video recorded in Viewer v2 Presentation Mode (`V`) + Compare Mode with own voice or written captions (**zero AI voiceover**), uploaded with `<team_code>.py` | Video verified 3–5 min, covers all 4 rubric pillars (`35/30/20/15`), both deliverables uploaded before deadline. |

---

## 2. Phase Dependencies & Risk Mitigation

| Risk | Probability | Impact | Mitigation / Fallback Trigger |
| :--- | :---: | :---: | :--- |
| CPU spikes on 205-order maps | Low | **Catastrophic (`-24%`)** | 2-stage funnel (`O(1)` pre-score -> exact rollout on top `6–8` per `(hub, class)`), per-tick memoization, AABB fast-reject, `SafetyShield` fast-path (`< 8,000 ms` total CPU = `3.75x` buffer). |
| Relay logic strands cargo or rots perishables | Low | High | **Pit-Stop Recharge** (cargo stays on drone — impossible to strand!) handles heavy single-drone long-range deliveries cleanly; `UNLOAD` relays strictly limited to multi-hop BFS monotone Gate 1 + idle-sprinter-present Gate 1b, never optional perishable relay. |
| Late-game hover survival hits moving storm or activating NFZ | Low | Medium | `SafetyShield` verifies `WorldPredictor` full hover rollout across `t_after_drop..239` with `0` NFZ hits and `final_battery > 1.5` before permitting hover-survival. |
| Overfitting to 4 public maps (`10%`) hurts 7 private maps (`60%`) | Medium | High | Tuning gated strictly on `0.70 * Synthetic_Final + 0.30 * Public_Final` with `0` crashes/NFZ/invalid hard constraints and frozen test suite. |
| Missing time for 30% Explanatory Video | Medium | High | Hard code freeze at **H3.5**; lean 2-file tests save ~60 min up front. |

---

## 3. 4-Minute Explanatory Video Script Blueprint (`30%` of Final Round)

> **Voice Rule:** Own voice or clear written captions ONLY. **AI-generated voiceovers are strictly prohibited.** Press **`V`** in Viewer v2 for Presentation Mode.

1. **`0:00 – 1:00` | Strategy & Trade-offs (`35%` of video):**
   - Exact scoring math (`700+` on-time vs `225` late cliff; projected-final efficiency linearization eliminating early `coverage_factor` bias; `0.30 * Worst_Map` `-24%` guillotine).
   - Why 2-Stage Forward-Physics + Regret-2 + Pit-Stop Recharge beat both naive greedy and MILP.
   - Signature mechanics: hazard-aware wind-compensated `19.2u/24.2u` rim docking, full-budget `HEAVY -> RUNNER -> SCOUT` draft order, 1-pad charge serialization, and late-game hover survival.
2. **`1:00 – 2:30` | Live Replay Walkthrough (`30%` of video):**
   - Viewer v2 **Compare Mode (`A` baseline `151.51` vs `B` final)** on `pub_04_frontier_relay` (`V` mode, `L` labels ON): early `scan_R1`, `pit_chg_H3` / `relay_H3` + 0-tick handoff, `nfz_detour`, `pre_bo_chg`, plus `pub_03_cold_chain_surge` 3-stop batching & `pub_01` storm-free `H2` rim docking / NFZ-rim delivery.
3. **`2:30 – 3:30` | Generalization & Edge Cases (`20%` of video):**
   - Zero hardcoded IDs/coords; blind tick-0 hedging blending `default_fleet` heavy floor + full-budget big-battery spend; 7 synthetic unseen-map stress suite (`archipelago`, tight `550` budget, 4-pad rotating blackouts, 205-order storm, 1-hub all-outage).
   - `SafetyShield` PNR + post-deliver weight subtraction + `24.995/19.995` rounding defense + `try/except Exception` fallback.
4. **`3:30 – 4:00` | Clarity, AI Workflow Disclosure & Honest Limitations (`15%` of video):**
   - Transparent summary of AI-assisted spec forensics, independent adversarial review catching P0 physics/math bugs, TDD verification, and human architecture/anti-overfitting control.
   - Candid weaknesses: blind tick-0 drafting cannot see future order weight distribution directly (mitigated by `default_fleet` + class floors), and post-20-tick wind shifts rely on horizon battery buffers rather than stochastic forecasting.
