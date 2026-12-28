# Requirements Traceability Matrix & Audit (v2) — Decode the Storm

> Produced via `hackathon-analyzer`, updated with exact `skyfleet/*.py` line references and lean 2-file test targets (`tests/eval_suite.py` + `tests/test_invariants.py`). All implementation tests remain honestly marked **`Planned`** pending Stage 2 green light.

## 1. End-to-End Traceability Matrix

| Req ID | Source | Architecture Component | Implementation Task | Acceptance Test / Command | Coverage Status |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `REQ-01` | PDF pp. 7, 15; `run.py:130` | Single-file `<team_code>.py` | Task 8 | `py run.py --bot <file> --check --all` | Planned |
| `REQ-02` | PDF p. 7; `API_REFERENCE.md` | `SkyFleetController` interface | Task 2, Task 7 | `tests/eval_suite.py::test_11_map_benchmark` | Planned |
| `REQ-03` | PDF p. 7; `run.py:160-207` | Stateless `select_fleet` + `<15ms` `__init__` | Task 4 | `tests/test_invariants.py::test_drafter_stateless_and_fast_init` | Planned |
| `REQ-04` | PDF p. 3; `validator.py:45-100` | `TopologyFleetDrafter` | Task 4 | `tests/test_invariants.py::test_drafter_extreme_budgets_low_pads_and_heavy_default` | Planned |
| `REQ-05` | PDF p. 8; `validator.py:103-239` | Sequential `PreValidator` | Task 3 | `tests/test_invariants.py::test_prevalidator_rounding_and_exact_weight` | Planned |
| `REQ-06` | PDF pp. 1, 2; `README.md` | Python 3.9+ `from __future__` | Tasks 2–8 | `py run.py --bot <file> --check --all` | Planned |
| `REQ-07` | PDF p. 9; `security.py:12-34` | Allowed stdlib + `skyfleet.helpers` | Tasks 2–8 | `tests/eval_suite.py::test_ast_security_and_determinism` | Planned |
| `REQ-08` | PDF pp. 9, 15; `run.py:30-32` | 2-stage funnel + memoization + AABB | Tasks 5, 7, 8 | `tests/eval_suite.py::test_205_order_timing_budget` | Planned |
| `REQ-09` | PDF pp. 5, 15; `run.py:418-437` | Explicit ID tie-breaks + `sorted(...)` sets | Tasks 7, 8 | `tests/eval_suite.py::test_cross_process_determinism` & `--check --all` | Planned |
| `REQ-10` | PDF p. 12; `README.md` | Pure geometry/topology logic | Tasks 4, 6 | `tests/eval_suite.py::test_renamed_hubs_invariance` | Planned |
| `REQ-11` | PDF pp. 14, 15; `README.md` | 4-min Video Blueprint + `debug_label` | Phase 5 | Human verification: 3–5 min video covers 4 rubric pillars | Planned (Human) |
| `REQ-12` | PDF p. 9; `README.md` | Immutable `skyfleet/` & `scenarios/` | All Tasks | `git diff skyfleet/ scenarios/ run.py` == empty | Verified (Stage 1) |
| `REQ-13` | PDF p. 9; `security.py:29-145` | Zero disallowed imports (no `time`!) | Tasks 2–8 | `validate_bot_source()` in `tests/eval_suite.py` | Planned |
| `REQ-14` | PDF p. 9; `security.py:36-82,327` | No `open`/`eval`/`BaseException` loads | Tasks 2–8 | `validate_bot_source()` in `tests/eval_suite.py` | Planned |
| `REQ-15` | PDF p. 9; `security.py:100-150` | No dynamic `getattr`/dunder attrs | Tasks 2–8 | `validate_bot_source()` in `tests/eval_suite.py` | Planned |
| `REQ-16` | PDF pp. 14, 15; `README.md` | Own voice or captions video rule | Phase 5 | Human pre-upload audit (zero AI voiceover) | Planned (Human) |
| `REQ-17` | PDF p. 9; `security.py:367` | Original team-authored controller | All Tasks | Original code provenance (private repo) | Verified (Stage 1) |
| `REQ-18` | PDF p. 6; `engine.py:693-695,783-825` | `WorldPredictor` + `HazardRouter` + `24.995/19.995` | Tasks 2, 3 | `tests/test_invariants.py::test_world_predictor_engine_parity_surge_and_bounce` + `test_perimeter_aim_edge_clamp_inward_fallback` + `test_crabbing_guard_heavy_in_storm_nfz` | Planned |
| `REQ-19` | PDF p. 6; `engine.py:944-962,1075-1085` | `SafetyShield` post-deliver weight + hover survival | Task 3 | `tests/test_invariants.py::test_safety_shield_post_deliver_weight_and_exact_zero` + `test_end_of_horizon_hover_survival_and_storm_guard` | Planned |
| `REQ-20` | PDF p. 8; `engine.py:840-1017` | Sequential `PreValidator` + exact weight sum | Task 3 | `tests/test_invariants.py::test_prevalidator_drops_expired_cargo_refs` + `test_prevalidator_rounding_and_exact_weight` | Planned |
| `REQ-21` | PDF pp. 4–6; `engine.py:1019-1038` | 1-pad `CHARGE` serialization + blackout pre-charge | Tasks 2, 7 | `tests/test_invariants.py::test_one_pad_charge_serialization` + `test_all_hubs_outage_docks_safely` | Planned |
| `REQ-22` | PDF pp. 4, 6; `engine.py:441-505,1042-1043` | `wind(tau+1)` storms, `first_warn+10`, hazard rim | Task 2 | `tests/test_invariants.py::test_hazard_aware_rim_recovers_nfz_border_and_storm_hub` + `test_nfz_warning_detour_zero_hits` | Planned |
| `REQ-23` | PDF p. 6; `scoring.py:32-47`; `engine.py:869-905` | Perishable-first bundles + exact pit-stop freshness | Tasks 5, 6 | `tests/test_invariants.py::test_perishable_sequenced_first` | Planned |
| `REQ-24` | PDF pp. 4, 6; `engine.py:525-560` | Smart Recon Timing + `SCOUT` sweeps | Task 5 | `tests/eval_suite.py::test_11_map_benchmark` (`100%` recon scanned) | Planned |
| `REQ-25` | PDF pp. 3, 5; `engine.py:721,880-935` | `HEAVY->RUNNER->SCOUT` + sequential `PreValidator` | Tasks 4, 6 | `tests/test_invariants.py::test_same_tick_handoff_sequential_prevalidator` | Planned |
| `REQ-26` | PDF p. 11; `scoring.py:72-95` | Projected-final `ScoreRate` + Bayesian `W_tot` | Task 7 | `tests/test_invariants.py::test_score_rate_critical_beats_standard_tick10` + `test_regret2_protects_heavy_cargo` | Planned |
| `REQ-27` | PDF p. 11; `scoring.py:114-142` | 1–2 stop + `O(K)` 3rd-stop + rim dock + backlog return | Tasks 2, 5, 7 | `tests/eval_suite.py::test_11_map_benchmark` (`eff_raw >= 55`, `cov == 1.0`) | Planned |
| `REQ-28` | PDF p. 11; `scoring.py:85-90,147` | `early_bonus` slack term + late `recharge_ticks -> 0` | Task 7 | `tests/eval_suite.py::test_11_map_benchmark` | Planned |
| `REQ-29` | PDF pp. 10, 11; `scoring.py:103-112` | `SafetyShield` + NFZ-free rim & detours | Tasks 2, 3 | `tests/eval_suite.py::test_11_map_benchmark` (`safety == 125.0` across 11 maps) | Planned |
| `REQ-30` | PDF p. 10; `scoring.py:194-205` | 7-map synthetic suite + `default_fleet` hedge + `try/except` | Tasks 1, 4, 7, 8 | `tests/test_invariants.py::test_exception_fallback_survives` | Planned |
| `REQ-31` | PDF pp. 5, 12; `engine.py:880-935,1007-1017` | Pit-Stop Recharge + Multi-Hop BFS Relays | Task 6 | `tests/test_invariants.py::test_multihop_bfs_relay_and_pitstop_recharge` + `syn_05_archipelago_relay` | Planned |
| `REQ-32` | PDF pp. 7, 13, 14 | Causal `debug_label` on all actions (`<= 32` chars) | Tasks 3–7 | `tests/test_invariants.py::test_prevalidator_rounding_and_exact_weight` | Planned |

---

## 2. Coverage & Gap Audit (`hackathon-analyzer`)
- **Total Requirements:** `32` (`11` Mandatory, `6` Prohibited, `8` Physics/Rule, `7` Rubric/Optimization) — `32 / 32` (`100%`) mapped to exact v2 design modules and lean 2-file tests (`30` automated, `2` human video rules).
- **Review-Identified Defects Resolved:** All 5 P0 defects (`PreValidator` rounding, wind edge-clamping & crabbing guard, `SafetyShield` post-deliver weight & exact-zero deliver, `ScoreRate` `coverage_factor`/running-`(U,B)` distortion, global rollout cap starvation + blind draft budget/heavy bugs) and all P1 parity/relay/pad/rim/end-game upgrades are now wired cleanly into `ARCHITECTURE.md` and `docs/superpowers/plans/2026-12-28-decode-the-storm-controller.md`.
- **Evidence Gaps:** Stage 2 coding has not started yet, so Stage 2 checks remain **`Planned`**.
