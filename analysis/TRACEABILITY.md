# Requirements Traceability Matrix & Audit — Decode the Storm

> Produced via `hackathon-analyzer`. Maps every contest source to its requirement ID, architecture component, TDD implementation task (`docs/superpowers/plans/2026-12-28-decode-the-storm-controller.md`), and acceptance test. All implementation tests are honestly marked **`Planned`** pending Stage 2 approval.

## 1. End-to-End Traceability Matrix

| Req ID | Source | Architecture Component | Implementation Task | Acceptance Test / Command | Coverage Status |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `REQ-01` | PDF pp. 7, 15; `run.py:130` | Single-file `<team_code>.py` | Task 8 | `py run.py --bot <file> --check --all` | Planned |
| `REQ-02` | PDF p. 7; `API_REFERENCE.md` | `SkyFleetController` interface | Task 2, Task 7 | `tests/test_controller_contract.py` | Planned |
| `REQ-03` | PDF p. 7; `run.py:194-205` | `TopologyFleetDrafter` (stateless) | Task 4 | `tests/test_drafter.py::test_select_fleet_stateless` | Planned |
| `REQ-04` | PDF p. 3; `validator.py:45-100` | `TopologyFleetDrafter` | Task 4 | `tests/test_drafter.py::test_budget_and_size_bounds` | Planned |
| `REQ-05` | PDF p. 8; `validator.py:103-239` | `PreValidator` | Task 3 | `tests/test_safety_shield.py::test_plain_list_unique_drones` | Planned |
| `REQ-06` | PDF pp. 1, 2; `README.md` | Python 3.9+ `from __future__` | Task 2–8 | `py run.py --bot <file> --check --all` | Planned |
| `REQ-07` | PDF p. 9; `security.py:12-34` | Allowed stdlib + `skyfleet.helpers` | Task 2–8 | `tests/test_sandbox.py::test_ast_security_clean` | Planned |
| `REQ-08` | PDF pp. 9, 15; `run.py:30-32` | Deterministic caps (`TOP_K=12`, `MAX_ROLLOUTS=240`) | Task 5, Task 7, Task 8 | `tests/test_eval_harness.py::test_205_order_timing_budget` | Planned |
| `REQ-09` | PDF pp. 5, 15; `run.py:418-437` | Explicit ID tie-breakers, fixed seed | Task 7, Task 8 | `py run.py --bot <file> --check --all` (2x replay diff) | Planned |
| `REQ-10` | PDF p. 12; `README.md` | Geometry/topology-driven logic only | Task 4, Task 6 | `tests/test_eval_harness.py::test_renamed_hubs_invariance` | Planned |
| `REQ-11` | PDF pp. 14, 15; `README.md` | 4-min Video Blueprint + `debug_label` | Task 8 (Phase 5) | Human verification: 3–5 min video covers 4 rubric pillars | Planned (Human) |
| `REQ-12` | PDF p. 9; `README.md` | Immutable `skyfleet/` & `scenarios/` | All Tasks | `git diff skyfleet/ scenarios/ run.py` == empty | Verified (Stage 1) |
| `REQ-13` | PDF p. 9; `security.py:29-145` | Zero disallowed imports (no `time`!) | Task 2–8 | `validate_bot_source()` in `tests/test_sandbox.py` | Planned |
| `REQ-14` | PDF p. 9; `security.py:36-80` | No `open`/`BaseException` aliases | Task 2–8 | `validate_bot_source()` in `tests/test_sandbox.py` | Planned |
| `REQ-15` | PDF p. 9; `security.py:100-150` | No dynamic `getattr`/dunder attrs | Task 2–8 | `validate_bot_source()` in `tests/test_sandbox.py` | Planned |
| `REQ-16` | PDF pp. 14, 15; `README.md` | Own voice or captions video rule | Phase 5 | Human pre-upload audit (zero AI voiceover) | Planned (Human) |
| `REQ-17` | PDF p. 9; `security.py:294-319` | Original team-authored controller | All Tasks | Original code provenance | Verified (Stage 1) |
| `REQ-18` | PDF p. 6; `engine.py:697-760` | `WorldPredictor` + `HazardRouter` | Task 2 | `tests/test_physics_router.py::test_rollout_matches_engine` | Planned |
| `REQ-19` | PDF p. 6; `engine.py:1022-1047` | `SafetyShield` PNR + rounding slack | Task 3 | `tests/test_safety_shield.py::test_zero_crashes_all_maps` | Planned |
| `REQ-20` | PDF p. 8; `engine.py:762-975` | `PreValidator` + `19.2u/24.2u` aim | Task 2, Task 3 | `tests/test_safety_shield.py::test_zero_invalid_actions` | Planned |
| `REQ-21` | PDF pp. 4–6; `engine.py:986-1006` | Blackout pre-charge + pad throttling | Task 2, Task 7 | `tests/test_dispatcher.py::test_blackout_warning_precharge` | Planned |
| `REQ-22` | PDF pp. 4, 6; `engine.py:425-475` | Tangent NFZ detours + storm rollout | Task 2 | `tests/test_physics_router.py::test_nfz_warning_detour_zero_hits` | Planned |
| `REQ-23` | PDF p. 6; `scoring.py:32-47` | Perishable-first sequencer + relay gate | Task 5, Task 6 | `tests/test_bundler.py::test_perishable_sequenced_first` | Planned |
| `REQ-24` | PDF pp. 4, 6; `engine.py:495-525` | `ReconPlanner` (dedicated + piggyback) | Task 5 | `tests/test_bundler.py::test_recon_sweep_unlocks_early` | Planned |
| `REQ-25` | PDF pp. 3, 5; `engine.py:678,815-865` | `HEAVY->RUNNER->SCOUT` draft + handoff | Task 4, Task 6 | `tests/test_relay.py::test_same_tick_handoff_zero_invalid` | Planned |
| `REQ-26` | PDF p. 11; `scoring.py:72-95` | Exact `scoring.py` marginal rate | Task 7 | `tests/test_dispatcher.py::test_ontime_cliff_prioritization` | Planned |
| `REQ-27` | PDF p. 11; `scoring.py:114-142` | 1–2 stop bundler + perimeter docking | Task 2, Task 5 | `tests/test_eval_harness.py::test_efficiency_and_coverage` | Planned |
| `REQ-28` | PDF p. 11; `scoring.py:85-90,147` | `early_bonus` slack term in objective | Task 7 | `tests/test_eval_harness.py::test_early_bonus_positive` | Planned |
| `REQ-29` | PDF pp. 10, 11; `scoring.py:103-112` | `SafetyShield` + NFZ hard avoidance | Task 2, Task 3 | `tests/test_eval_harness.py::test_full_125_safety` | Planned |
| `REQ-30` | PDF p. 10; `scoring.py:194-205` | Synthetic 7-map suite + `try/except` | Task 1, Task 7, Task 8 | `tests/test_dispatcher.py::test_exception_fallback_survives` | Planned |
| `REQ-31` | PDF pp. 5, 12; `engine.py:815-865` | Stateless Monotone Relay Generator | Task 6 | `tests/test_relay.py::test_frontier_and_archipelago_relays` | Planned |
| `REQ-32` | PDF pp. 7, 13, 14 | Causal `debug_label` on all actions | Task 3–7 | `tests/test_safety_shield.py::test_debug_labels_present_and_le32` | Planned |

---

## 2. Coverage & Gap Audit (`hackathon-analyzer`)
- **Total Requirements Identified:** `32` (`11` Mandatory, `6` Prohibited, `8` Physics/Rule, `7` Rubric/Optimization).
- **Design Coverage:** `32 / 32` (`100%`) mapped to an explicit architecture module and implementation task.
- **Automated Verification Coverage:** `30 / 32` mapped to deterministic `pytest` / `run.py --check --all` checks; `2 / 32` (`REQ-11`, `REQ-16` — Explanatory Video narration & content quality) require human verification in Phase 5.
- **Evidence Gaps (Honest Accounting):**
  - Implementation has **not yet started** (respecting the pre-implementation approval gate), so all Stage 2 tests remain **`Planned`**.
  - The 7 official private scenarios cannot be inspected directly; synthetic maps (`Task 1`) are a proxy and do not guarantee exact distribution match — hence blind tick-0 hedging and `SafetyShield` invariants remain mandatory.
