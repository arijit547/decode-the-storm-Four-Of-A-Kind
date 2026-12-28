# Phased Implementation Plan & 5-Hour Hackathon Schedule — Decode the Storm

> Produced via `hackathon-analyzer` + `agentic-engineering` + `karpathy-guidelines`. Sequences work strictly MVP-first with observable, machine-verifiable exit criteria at every phase and a hard Hour-3.5 code freeze protecting the 30% Explanatory Video.

---

## 1. Master 5-Hour Timeline

| Window | Phase | Primary Deliverable | Exit Criterion (Machine-Verifiable) |
| :--- | :--- | :--- | :--- |
| **H0.0 – H0.5** | **Phase 0: Eval & Synthetic Unseen Suite** | `tests/synthetic_maps.py` (7 adversarial unseen maps mirroring private rubric) + `tests/test_eval_harness.py` | `py -m pytest tests/test_eval_harness.py` runs baseline across 4 public + 7 synthetic maps and prints composite `0.7*Avg + 0.3*Min` ledger. |
| **H0.5 – H1.5** | **Phase 1: Zero-Crash MVP (`WorldPredictor` + `HazardRouter` + `SafetyShield`)** | Working single-file controller with exact forward rollout, wind-compensated `19.2u/24.2u` perimeter aiming, NFZ tangent detours, `SafetyShield` PNR override, and zero-invalid pre-validator | `py run.py --check --all` PASS; **`0` crashes, `0` NFZ hits, `0` invalid actions** (`safety == 125.0`) across all 4 public + 7 synthetic maps; public aggregate `>= 500`. |
| **H1.5 – H2.5** | **Phase 2: Economic Core (`CandidateGenerator` + `Regret2Dispatcher` + `ReconPlanner`)** | 1–2 stop co-directional bundler, perishable-first sequencer, exact `scoring.py` marginal rate (with recharge-tick denominator), Regret-2 global matcher, early `SCOUT` recon sweeps, pad-aware blackout charging | `py run.py --check --all` PASS; `100%` recon scanned; `eff_raw >= 45`; public aggregate `>= 680` (with `Min >= 580`), `< 8,000 ms` CPU. |
| **H2.5 – H3.5** | **Phase 3: Unseen-Map Generalizers (`TopologyFleetDrafter` + Stateless Monotone Relays + Bounded Tuning)** | Pad-capped `HEAVY -> RUNNER -> SCOUT` draft, stateless 0-tick `UNLOAD->LOAD` relays for range-infeasible / asymmetric backlog hubs, bounded one-hypothesis tuning loop against synthetic unseen suite | `py run.py --check --all` PASS; `pub_04_frontier_relay` & `syn_archipelago` show strong relay lift with `0` stranded cargo; public + synthetic aggregate maximized, `max_tick_wall < 150 ms`. |
| **H3.5 – H4.0** | **Phase 4: HARD CODE FREEZE & Final Submission Audit** | Frozen `<team_code>.py`, full adversarial fuzz & `code-reviewer` / `python-reviewer` check, Compare-Mode replays exported (`viewer/baseline.json` vs `viewer/final.json`) | `py run.py --bot <team_code>.py --check --all` exits `0`; `git diff skyfleet/ scenarios/` empty; `pass^2 = 100%` determinism. |
| **H4.0 – H5.0** | **Phase 5: Explanatory Video Production & Upload (`30%` Weight)** | 3–5 minute video recorded in Viewer v2 Presentation Mode (`V`) + Compare Mode with own voice or written captions (**zero AI voiceover**), uploaded with `<team_code>.py` | Video verified 3–5 min, audible/legible, covers all 4 rubric pillars (`35/30/20/15`), both deliverables uploaded before deadline. |

---

## 2. Phase Dependencies & Risk Mitigation

```text
Phase 0 (Synthetic Eval Suite)
   └──► Phase 1 (Physics Rollout + HazardRouter + SafetyShield)  [CRITICAL PATH: eliminates crashes]
           ├──► Phase 2 (1-2 Stop Bundler + Regret-2 + Recon)    [HIGHEST SCORE GAIN: +200-300 pts]
           └──► Phase 3 (Topology Draft + Stateless Relays)      [WORST_MAP LIFT: pub_04 & archipelago]
                   └──► Phase 4 (Hard Freeze + --check Audit)
                           └──► Phase 5 (3-5 Min Video, 30% of Total Score)
```

| Risk | Probability | Impact | Mitigation / Fallback Trigger |
| :--- | :---: | :---: | :--- |
| Relay logic causes perishable rot or strands cargo on `pub_04` / synthetic maps | Medium | High | Strict monotone gate (`dist_bridge <= 0.62 * dist_cur`), no optional perishable relays, 100% stateless `UNLOAD`; if relay branch regresses `Min` at H3.2, disable Gate 2 (keep Gate 1 range-necessity only). |
| Per-tick CPU spikes on 205-order maps | Low | **Catastrophic (`-24%`)** | Deterministic caps (`TOP_K = 12`, `MAX_PAIRS = 24`, `MAX_ROLLOUTS = 240`), verified against `syn_06_205_order_storm` (`target < 8,000 ms` total CPU = `3.75x` safety margin under `30,000 ms` limit). |
| Overfitting weights to `pub_01..04` (`10%`) hurts private maps (`60%`) | Medium | High | Every parameter must derive from exact `scoring.py` physics; any tuning variant MUST improve **7-map synthetic unseen aggregate** AND not regress public `Min`. |
| Running out of time for the 30% Video | Medium | High | Hard code freeze at **H3.5** regardless of minor 5-pt ideas; pre-export Compare-Mode replays during H3.5–H4.0. |

---

## 3. 4-Minute Explanatory Video Script Blueprint (`30%` of Final Round)

> **Rule Reminder:** Use your own voice or clean written captions. **AI-generated voiceovers are strictly prohibited.** Press **`V`** in Viewer v2 for Presentation Mode.

1. **`0:00 – 1:00` | Strategy & Trade-offs (`35%` of video):**
   - Show the scoring math (`700+` on-time vs `225` late cliff; asymptotic `eff_raw / (eff_raw + 32)`; `0.30 * Worst_Map` guillotine).
   - Explain why we chose **Scoped Deterministic Forward-Physics + Regret-2 Assignment** over naive greedy (crashes, class starvation) and global MILP (timeout risk).
   - Explain two signature engineering tricks: (a) **Wind-Compensated `19.2u/24.2u` Perimeter Docking** (`cmd = Q - 0.35*wind`), and (b) **Pad-Capped `HEAVY -> RUNNER -> SCOUT` Draft Order** enabling 0-tick `UNLOAD -> LOAD` handoffs.
2. **`1:00 – 2:30` | Live Replay Walkthrough (`30%` of video):**
   - Open Viewer v2 **Compare Mode (`A` starter `151.51` vs `B` final controller)** on `pub_04_frontier_relay` (`V` Presentation Mode, `L` labels ON).
   - Step through three concrete causal moments using `debug_label`s:
     1. Early `SCOUT` sweeping `R1` at tick `25` (`scan_R1`) unlocking `8` hidden orders (`10.2%` of map value).
     2. `HEAVY` trunk relay into `H3` + 0-tick handoff to `SCOUT` + tangent detour around `NFZ-1` (`nfz_detour`).
     3. Proactive `pre_bo_chg` charging before `H3` blackout (`t=95..110`), followed by a quick clip of 2-stop cold-chain batching on `pub_03_cold_chain_surge`.
3. **`2:30 – 3:30` | Generalization & Edge Cases (`20%` of video):**
   - Explain zero hardcoded coordinates/IDs, blind tick-0 fleet hedging (`HEAVY/RUNNER/SCOUT` floors + pad cap + Voronoi `D_90` range detection), and the **7 synthetic unseen-map stress suite** (including `archipelago`, tight `550 cr` budgets, rotating blackouts, and 205-order storms).
   - Highlight the 1-step PNR `SafetyShield`, zero-invalid pre-validator, deterministic operation caps (no `import time`), and `try/except Exception` fallback preventing any `0.0` map.
4. **`3:30 – 4:00` | Clarity, AI Tooling Transparency & Honest Limitations (`15%` of video):**
   - Transparently note how AI coding assistants were used for spec forensics, synthetic stress-test generation, TDD verification, and code review while human judgment owned architecture and anti-overfitting discipline.
   - Share 2 candid weaknesses: (1) tick-0 drafting cannot observe future order weights directly, so extreme 100%-heavy or 100%-light maps pay a small hedging tax; (2) routing relies on the 20-tick wind forecast and treats post-20-tick wind shifts via conservative battery margins rather than stochastic wind modeling.
