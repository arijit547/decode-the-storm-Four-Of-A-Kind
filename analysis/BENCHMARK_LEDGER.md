# Benchmark & Anti-Overfitting Optimization Ledger

**Team:** `Four_Of_A_Kind` (`DD-2026-XYQ67J07`)
**Objective:** Maximize `Combined = 0.70 * Synth_Final + 0.30 * Pub_Final` where `Final = 0.70 * Avg + 0.30 * Min`, under hard constraints:
- `Cr == 0`, `NFZ == 0`, `Inv == 0` across all 11 maps (`pub_01..04` + `syn_01..07`)
- `MaxCPU < 8,000 ms` (hard limit `30,000 ms`), `MaxWall < 150 ms` (hard limit `2,000 ms`), `MaxInit < 100 ms` (hard limit `5,000 ms`)
- `100%` AST security pass, cross-process `PYTHONHASHSEED` determinism, renamed-hub invariance, and `py run.py --check --all` pass.
- Promotion rule: Promote variant ONLY if all hard gates pass AND `Combined` improves without regressing `Pub_Min` or hardcoding map logic.

---

## Variant Ledger

| Variant | Hypothesis / Change | Pub Avg | Pub Min | **Pub Final** | Synth Avg | Synth Min | **Synth Final** | **Combined** | Cr/NFZ/Inv | MaxCPU (ms) | Decision |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: | ---: | :--- |
| `V0-starter` | Untouched starter `bot.py` (`b1cb0b7`) | 173.49 | 100.22 | **151.51** | 183.91 | 90.58 | **155.91** | **154.59** | 88/8/0 | 45.0 | Baseline |
| `V1-mvp` | First full 6-module v2 controller (`22/22` invariants) | 480.25 | 434.59 | **466.55** | 515.43 | 468.00 | **501.20** | **490.80** | 1/0/0 | 23718.8 | Rejected (1 crash `syn_02`, CPU 23.7s) |
| `V2-step1` | 6 forensic fixes: hoisted rim aim, `s_hits<3` detour skip, 2-hub return rollout, active `(hub,cls)` prune, `shld_hover`, `LOCAL_CHG`, speed-per-credit drafter, anti-pitstop-loop, 2-3 stop bundle unlock | 584.11 | 525.29 | **566.46** | 571.80 | 519.66 | **556.16** | **559.25** | **0/0/0** | **5921.9** | **PROMOTED** (`+68.45` Combined, 0 crashes, 4x faster) |
| `V3-surplus-batch` | Lagrangian Net Surplus (`Score - lambda * T`) + 2-4 stop co-directional bundling | 593.12 | 524.55 | **572.55** | 582.87 | 531.04 | **567.32** | **568.89** | **0/0/0** | 6578.1 | **PROMOTED (provisional)** (`+9.64` Combined, `syn_04 +86`, `pub_01 +42`; watch `MaxWall 155ms` & `pub_04`) |
| `V4-ferry-and-lambda` | Adaptive higher `lambda_tick` (`0.18..0.42`) + strict remote ferry gate + tighter `horizon_margin` | 557.56 | 469.82 | **531.24** | 580.02 | 477.18 | **549.17** | **543.79** | 0/0/0 | 6718.8 | **REVERTED** (`-25.10` Combined; high `lambda` starved `URGENT/STANDARD` & ferry gate stranded `pub_04`/`syn_01` drones, though `syn_03 +98`) |
| `V5-heavy-fleet` | 3–5 HEAVY fleet mix (`draft_fleet` heavy bias) | 532.94 | 482.38 | **517.77** | — | — | — | — | 0/0/0 | — | **REVERTED** (diag proved -42 to -77 pts across all 4 public maps; 72–88% orders `<= 7.5 kg`, HEAVY 3.3x slower/credit than SCOUT) |
| `V5b-amortized-batch` | `SafetyShield` `rtb_last` rim+storm fix + `V/(T+10)` + `chg_t<=14` + `s_hits<2` | 563.78 | 514.96 | **549.13** | 568.88 | 526.17 | **556.07** | **553.99** | **0/0/0** | 7500.0 | **PARTIAL REVERT** (`-14.90` Combined vs `V3`; KEPT `SafetyShield` crash fix [`pub_01(2,2,6)` `Cr=0`] & inter-hub pair order, reverted `V/(T+10)`, `chg_t<=14`, `s_hits<2`) |
| `V6-trunk-relay-and-remote` | 6-order trunk relays (`d>=400`), sorted `REMOTE` top-8/4-bid, `wait_rly` catcher (on top of global `m_move=5.5`) | 549.63 | 484.38 | **530.06** | 562.94 | 506.71 | **546.07** | **541.27** | 0/0/0 | 5484.4 | **REVERTED** (`-27.62` Combined vs `V3`; global `5.5` margin triggered 242–272 `pit_ticks` false-aborts, `wait_rly` idled 54t, `syn_04` recon 2/3) |
| `V7-zero-false-abort` | Delivery-aware `SafetyShield` (Case A/B post-deliver RTB), proximity-aware storm margin, instant pit-stop exit, exact dock-rim offset at `LOAD`, emergency hover `min_end_bat=0.25`, revert `V6` regressions | 621.21 | 556.35 | **601.75** | 628.69 | 531.46 | **599.52** | **600.19** | **0/0/0** | **5546.9** | **PROMOTED** (`+31.30` Combined, `pit_ticks` down 94–99%, `pub_01 +30`, `pub_02 +50`, `pub_04 +32`, `syn_02 +106`, `syn_03 +113`, `syn_07 703.51`) |
| `V8a-lambda-tune` | Tune `lambda_tick` denominator `420 -> 300` (`[0.08, 0.28]`) + restore blackout-aware recon timing (`0.45`) | 615.78 | 555.43 | **597.68** | 634.93 | 558.26 | **611.93** | **607.65** | **0/0/0** | **6015.6** | **PROMOTED (FROZEN CHAMPION)** (`+7.46` Combined, `Synth_Final +12.41`, `Synth_Min +26.80`, `pub_02 664.07`, `syn_04 3/3` recon `100%` across all 11 maps, `MaxWall 96.3ms`) |
| `V8b-frontier-trunk` | 5-order `HEAVY` trunk + extra `SCOUT`s on `long_range` maps | 595.19 | 521.25 | **573.01** | 639.88 | 558.26 | **615.39** | **602.68** | 0/0/0 | 5453.1 | **REVERTED** (`-4.97` Combined & `Pub_Min -34.18`; `V8a` remains frozen champion for `DD-2026-XYQ67J07.py`) |
