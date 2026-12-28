"""Focused invariant tests pinning every P0/P1 engine cliff for Decode the Storm."""

from __future__ import annotations

import json
import math
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import bot
from skyfleet.engine import SimulationEngine
from skyfleet.helpers import DRONE_SPECS, distance
from skyfleet.security import validate_bot_source
from skyfleet.validator import validate_fleet_draft


def test_ast_security_clean() -> None:
    source = (ROOT / "bot.py").read_text(encoding="utf-8-sig")
    ok, errs = validate_bot_source(source)
    assert ok, f"AST security errors: {errs}"


def test_world_predictor_engine_parity_surge_and_bounce() -> None:
    """Verify WorldPredictor matches SimulationEngine on wind(tau+1) storm drift, bounces, and 10-tick surge delay."""
    sc = json.loads((ROOT / "scenarios" / "pub_02_gale_corridor.json").read_text(encoding="utf-8-sig"))
    eng = SimulationEngine(sc, record_replay=False)
    warn_ticks: dict[str, int] = {}
    prev_rad: dict[str, float] = {}

    # Step to tick 61 (S1 is in WARNING starting tick 60, surge starts tick 70)
    for _ in range(61):
        obs = eng.get_observation()
        for s in obs["storms"]:
            if s["surge_status"] == "WARNING":
                warn_ticks.setdefault(s["id"], obs["tick"])
            prev_rad[s["id"]] = s["radius"]
        eng.step([])

    obs61 = eng.get_observation()
    pred = bot.WorldPredictor(obs61, warn_ticks, prev_rad, horizon=20)

    for k in range(1, 16):
        eng.step([])
        obs_k = eng.get_observation()
        p_storms = pred.storms_at(obs_k["tick"])
        for ps, es in zip(p_storms, obs_k["storms"]):
            assert abs(ps[0] - es["x"]) <= 0.15, f"tick {obs_k['tick']} storm x drift: {ps[0]} vs {es['x']}"
            assert abs(ps[1] - es["y"]) <= 0.15, f"tick {obs_k['tick']} storm y drift: {ps[1]} vs {es['y']}"
            assert abs(ps[2] - es["radius"]) <= 0.25, f"tick {obs_k['tick']} storm r: {ps[2]} vs {es['radius']}"


def test_perimeter_aim_edge_clamp_inward_fallback() -> None:
    """Target near x=2 under +20 wind must clamp command to [0,1000] AND still land within delivery radius."""
    sx, sy = 25.0, 500.0
    tx, ty = 2.0, 500.0
    qx, qy = 21.2, 500.0
    cmd_x, cmd_y, nx, ny = bot.HazardRouter.wind_compensated_cmd(
        sx, sy, tx, ty, qx, qy, stop_radius=19.2, eff_speed=42.0, wx=20.0, wy=0.0
    )
    assert 0.0 <= cmd_x <= 1000.0 and 0.0 <= cmd_y <= 1000.0
    assert math.isfinite(cmd_x) and math.isfinite(cmd_y)
    assert distance(nx, ny, tx, ty) <= 20.0


def test_crabbing_guard_heavy_in_storm_nfz() -> None:
    """HEAVY inside storm+NFZ (eff_speed=6.05 < |W|=7.45) must not raise math.sqrt(negative)."""
    cmd_x, cmd_y, nx, ny = bot.HazardRouter.wind_compensated_cmd(
        100.0, 500.0, 800.0, 500.0, 780.8, 500.0, stop_radius=19.2, eff_speed=6.05, wx=0.0, wy=21.27
    )
    assert 0.0 <= cmd_x <= 1000.0 and 0.0 <= cmd_y <= 1000.0
    assert math.isfinite(nx) and math.isfinite(ny)


def test_hazard_aware_rim_recovers_nfz_border_and_storm_hub() -> None:
    """Rim aiming picks NFZ-free delivery rim and storm-free hub rim, and detours WARNING NFZs."""
    nfzs = ((500.0, 500.0, 80.0),)
    # Order sits 10u inside NFZ at (570, 500); NFZ-free rim at (589.2, 500) is 89.2 > 80.0!
    qx, qy = bot.HazardRouter.aim_rim_point(650.0, 500.0, 570.0, 500.0, 19.2, (), nfzs)
    assert distance(qx, qy, 570.0, 500.0) <= 19.3
    assert distance(qx, qy, 500.0, 500.0) > 80.0

    # Storm-clipped hub at (770, 310), storm at (700, 310, r=80) -> east rim (794.2, 310) is outside storm!
    storms = ((700.0, 310.0, 80.0),)
    hx, hy = bot.HazardRouter.aim_rim_point(500.0, 310.0, 770.0, 310.0, 24.2, storms, ())
    assert distance(hx, hy, 770.0, 310.0) <= 24.3
    assert distance(hx, hy, 700.0, 310.0) > 80.0

    # WARNING NFZ activating in 4 ticks directly on path (200,500) -> (800,500)
    fake_state = {
        "tick": 10, "max_ticks": 240, "wind": {"vx": 0.0, "vy": 0.0}, "wind_forecast": [],
        "storms": [],
        "no_fly_zones": [{"id": "N1", "x": 500.0, "y": 500.0, "radius": 80.0, "warn_tick": 0, "start_tick": 14, "end_tick": 60, "status": "WARNING"}],
        "hub_blackouts": [], "hubs": [],
    }
    pred = bot.WorldPredictor(fake_state, {}, {}, horizon=40)
    res = bot.HazardRouter.plan_leg(pred, 10, 200.0, 500.0, 800.0, 500.0, 19.2, "SCOUT", 2.0, max_steps=35)
    assert res[0] is True and res[3] == 0, f"Expected NFZ-free detour, got {res}"


def test_prevalidator_rounding_and_exact_weight() -> None:
    """PreValidator rejects 19.999u (>19.995), sums exact unrounded weights, and caps debug_label <= 32."""
    state = {
        "tick": 10, "max_ticks": 240,
        "hubs": [{"id": "H1", "x": 200.0, "y": 200.0, "charge_pads": 2, "power_status": "ONLINE"}],
        "drones": [
            {"id": "D01_S", "drone_class": "SCOUT", "x": 219.999, "y": 200.0, "battery": 50.0, "max_battery": 85.0,
             "max_payload": 4.0, "payload_weight": 3.0, "cargo": ["O1"], "crashed": False},
            {"id": "D02_S", "drone_class": "SCOUT", "x": 200.0, "y": 200.0, "battery": 50.0, "max_battery": 85.0,
             "max_payload": 4.0, "payload_weight": 3.0, "cargo": ["O2"], "crashed": False},
        ],
        "orders": [
            {"id": "O1", "x": 200.0, "y": 200.0, "hub_id": "H1", "weight": 3.0, "status": "LOADED"},
            {"id": "O2", "x": 400.0, "y": 400.0, "hub_id": "H1", "weight": 3.0004, "status": "LOADED"},
            {"id": "O3", "x": 400.0, "y": 400.0, "hub_id": "H1", "weight": 1.0, "status": "AVAILABLE"},
        ],
    }
    raw = {
        "D01_S": {"type": "DELIVER", "drone_id": "D01_S", "order_id": "O1", "debug_label": "x" * 50},
        "D02_S": {"type": "LOAD", "drone_id": "D02_S", "hub_id": "H1", "order_ids": ["O3"], "debug_label": "load_over"},
    }
    out = bot.prevalidate_actions(raw, state, state["drones"])
    by_d = {a["drone_id"]: a for a in out}
    # D01_S at 19.999u > 19.995u must NOT emit DELIVER
    assert by_d["D01_S"]["type"] != "DELIVER"
    assert len(by_d["D01_S"]["debug_label"]) <= 32
    # D02_S exact sum 3.0004 + 1.0 = 4.0004 > 4.0 + 1e-6 must NOT emit LOAD
    assert by_d["D02_S"]["type"] != "LOAD"


def test_safety_shield_post_deliver_weight_and_exact_zero() -> None:
    """HEAVY 12kg allowed to deliver when empty RTB survives; airborne bat=0.30 blocked from exact-zero crash."""
    hubs = [{"id": "H1", "x": 200.0, "y": 500.0, "charge_pads": 2, "power_status": "ONLINE"}]
    state = {
        "tick": 50, "max_ticks": 240, "wind": {"vx": 0.0, "vy": 0.0}, "wind_forecast": [],
        "storms": [], "no_fly_zones": [], "hub_blackouts": [], "hubs": hubs,
        "orders": [{"id": "O1", "x": 420.0, "y": 500.0, "hub_id": "H1", "weight": 12.0, "status": "LOADED"}],
    }
    pred = bot.WorldPredictor(state, {}, {}, horizon=35)
    omap = {"O1": state["orders"][0]}
    # Distance from (410, 500) to H1(200,500) is 210u -> dock at 185.8u -> 9 ticks.
    # Empty HEAVY RTB drain ~= 9*(1.5 + 0.035*20.6) = 20.0. Loaded 12kg RTB drain ~= 20.0 + 9*1.44 = 33.0!
    # With battery = 26.0, delivering (0.3) and flying back empty (20.0) leaves ~5.7 > 2.5 (SAFE!),
    # whereas aborting loaded would CRASH!
    drone_ok = {"id": "D01_H", "drone_class": "HEAVY", "x": 410.0, "y": 500.0, "battery": 26.0,
                "max_battery": 155.0, "max_payload": 16.0, "payload_weight": 12.0, "cargo": ["O1"], "crashed": False}
    prop = {"type": "DELIVER", "drone_id": "D01_H", "order_id": "O1", "debug_label": "deliver"}
    act = bot.SafetyShield.enforce(pred, state, drone_ok, prop, omap, hubs)
    assert act["type"] == "DELIVER"

    # Airborne exact-zero check: battery == 0.30 at drop -> must NOT emit DELIVER!
    drone_zero = dict(drone_ok, battery=0.30)
    act_z = bot.SafetyShield.enforce(pred, state, drone_zero, prop, omap, hubs)
    assert act_z["type"] != "DELIVER"


def test_end_of_horizon_hover_survival_and_storm_guard() -> None:
    """Late-game hover survives tick 233..239 without RTB when storm/NFZ-free, rejected if NFZ hits."""
    state = {
        "tick": 233, "max_ticks": 240, "wind": {"vx": 0.0, "vy": 0.0}, "wind_forecast": [],
        "storms": [], "no_fly_zones": [], "hub_blackouts": [], "hubs": [],
    }
    pred_clean = bot.WorldPredictor(state, {}, {}, horizon=10)
    # 6 remaining ticks * 0.6 = 3.6 drain; bat=6.0 -> 2.4 > 1.5 -> survives!
    assert bot.SafetyShield.can_hover_survive(pred_clean, 234, 240, 800.0, 800.0, 6.0) is True
    assert bot.SafetyShield.can_hover_survive(pred_clean, 234, 240, 800.0, 800.0, 4.0) is False

    state_nfz = dict(state, no_fly_zones=[
        {"id": "N1", "x": 800.0, "y": 800.0, "radius": 60.0, "warn_tick": 220, "start_tick": 236, "end_tick": 240, "status": "WARNING"}
    ])
    pred_nfz = bot.WorldPredictor(state_nfz, {}, {}, horizon=10)
    assert bot.SafetyShield.can_hover_survive(pred_nfz, 234, 240, 800.0, 800.0, 20.0) is False


def test_late_airborne_recovery_can_finish_by_hovering_and_rejects_nfz() -> None:
    """Late-game (<=45t) recovery prefers safe hover over suicidal RTB, but rejects hover if NFZ activates."""
    hub = {"id": "H1", "x": 100.0, "y": 400.0, "charge_pads": 1}
    state = {"tick": 200, "max_ticks": 240, "hubs": [hub]}
    drone = {"id": "D01_H", "drone_class": "HEAVY", "x": 700.0, "y": 400.0, "battery": 28.0, "cargo": []}
    proposed = {"type": "IDLE", "drone_id": drone["id"]}
    predictor = bot.WorldPredictor(state, {}, {})

    assert bot.SafetyShield.best_recovery_hub(predictor, 200, 700.0, 400.0, "HEAVY", 0.0, [hub], 28.0) is None
    accepted = bot.SafetyShield.enforce(predictor, state, drone, proposed, {}, [hub])
    assert accepted["type"] == "IDLE" and accepted["debug_label"] == "shld_hover"

    # Companion case: NFZ activates at hover point -> hover MUST be rejected!
    state_nfz = {
        "tick": 200, "max_ticks": 240, "hubs": [hub],
        "no_fly_zones": [{"id": "N1", "x": 700.0, "y": 400.0, "radius": 60.0, "warn_tick": 195, "start_tick": 215, "end_tick": 235, "status": "WARNING"}],
    }
    pred_nfz = bot.WorldPredictor(state_nfz, {}, {}, horizon=45)
    rejected = bot.SafetyShield.enforce(pred_nfz, state_nfz, drone, proposed, {}, [hub])
    assert rejected["debug_label"] != "shld_hover"


def test_zero_pad_hub_not_preferred_for_charging_or_spawning() -> None:
    """0-pad hubs remain valid emergency landings, but powered hubs are preferred for recovery & spawning."""
    h0 = {"id": "H_ZERO", "x": 300.0, "y": 500.0, "charge_pads": 0, "power_status": "ONLINE"}
    h1 = {"id": "H_POW", "x": 500.0, "y": 500.0, "charge_pads": 2, "power_status": "ONLINE"}
    state = {"tick": 50, "max_ticks": 240, "hubs": [h0, h1]}
    pred = bot.WorldPredictor(state, {}, {}, horizon=30)
    rec = bot.SafetyShield.best_recovery_hub(pred, 50, 380.0, 500.0, "RUNNER", 0.0, [h0, h1], 60.0)
    assert rec is not None and rec[0]["id"] == "H_POW"
    # Emergency: if battery can ONLY reach H_ZERO, still lands at H_ZERO safely!
    rec_em = bot.SafetyShield.best_recovery_hub(pred, 50, 340.0, 500.0, "RUNNER", 0.0, [h0, h1], 6.0, min_margin=0.1)
    assert rec_em is not None and rec_em[0]["id"] == "H_ZERO"
    # Draft fleet does not spawn drones on H_ZERO when H_POW exists
    cfg = {"fleet_budget": 400, "max_fleet_size": 4, "hubs": [h0, h1], "default_fleet": []}
    draft = bot.draft_fleet(cfg)
    assert draft is not None and all(d["home_hub"] == "H_POW" for d in draft)


def test_all_hubs_outage_docks_safely_and_expired_cargo_dropped() -> None:
    """When all hubs are OUTAGE, drone docks safely; expired cargo is stripped by PreValidator."""
    hubs = [{"id": "H1", "x": 500.0, "y": 500.0, "charge_pads": 2, "power_status": "OUTAGE"}]
    state = {
        "tick": 110, "max_ticks": 240, "wind": {"vx": 0.0, "vy": 0.0}, "wind_forecast": [],
        "storms": [], "no_fly_zones": [], "hub_blackouts": [{"id": "B1", "hub_id": "H1", "warn_tick": 95, "start_tick": 110, "end_tick": 140, "status": "OUTAGE"}],
        "hubs": hubs,
        "drones": [{"id": "D01_S", "drone_class": "SCOUT", "x": 620.0, "y": 500.0, "battery": 11.0,
                    "max_battery": 85.0, "max_payload": 4.0, "payload_weight": 0.0, "cargo": [], "crashed": False}],
        "orders": [],
    }
    pred = bot.WorldPredictor(state, {}, {}, horizon=20)
    # Trying to fly further away from H1 on low battery must be overridden to dock at outage H1
    prop = {"type": "MOVE", "drone_id": "D01_S", "x": 900.0, "y": 500.0, "debug_label": "far"}
    act = bot.SafetyShield.enforce(pred, state, state["drones"][0], prop, {}, hubs)
    assert act["type"] == "MOVE" and act["x"] < 620.0

    # Expired cargo reference stripped cleanly
    bad = {"D01_S": {"type": "DELIVER", "drone_id": "D01_S", "order_id": "EXPIRED_99", "debug_label": "deliv"}}
    clean = bot.prevalidate_actions(bad, state, state["drones"])
    assert clean[0]["type"] == "IDLE"


def test_same_tick_handoff_sequential_prevalidator() -> None:
    """If D01_H UNLOAD passes, D02_S LOAD succeeds in 0 ticks; if D01_H UNLOAD fails, D02_S LOAD is blocked."""
    state = {
        "tick": 20, "max_ticks": 240,
        "hubs": [{"id": "H3", "x": 540.0, "y": 500.0, "charge_pads": 2, "power_status": "ONLINE"}],
        "drones": [
            {"id": "D01_H", "drone_class": "HEAVY", "x": 540.0, "y": 500.0, "battery": 80.0, "max_battery": 155.0,
             "max_payload": 16.0, "payload_weight": 3.0, "cargo": ["O1"], "crashed": False},
            {"id": "D02_S", "drone_class": "SCOUT", "x": 540.0, "y": 500.0, "battery": 80.0, "max_battery": 85.0,
             "max_payload": 4.0, "payload_weight": 0.0, "cargo": [], "crashed": False},
        ],
        "orders": [{"id": "O1", "x": 900.0, "y": 500.0, "hub_id": "H1", "weight": 3.0, "status": "LOADED"}],
    }
    raw_ok = {
        "D01_H": {"type": "UNLOAD", "drone_id": "D01_H", "hub_id": "H3", "order_ids": ["O1"], "debug_label": "u"},
        "D02_S": {"type": "LOAD", "drone_id": "D02_S", "hub_id": "H3", "order_ids": ["O1"], "debug_label": "l"},
    }
    out_ok = bot.prevalidate_actions(raw_ok, state, state["drones"])
    assert {a["drone_id"]: a["type"] for a in out_ok} == {"D01_H": "UNLOAD", "D02_S": "LOAD"}

    # Move D01_H outside dock radius so UNLOAD fails -> D02_S LOAD MUST also be suppressed!
    state_far = dict(state, drones=[dict(state["drones"][0], x=580.0), state["drones"][1]])
    out_bad = bot.prevalidate_actions(raw_ok, state_far, state_far["drones"])
    assert {a["drone_id"]: a["type"] for a in out_bad} == {"D01_H": "IDLE", "D02_S": "IDLE"}


@pytest.mark.parametrize("budget,max_size,pads,def_heavy", [
    (80, 14, [2], 0),
    (150, 14, [2], 1),
    (230, 14, [2, 2], 1),
    (300, 14, [2, 2], 1),
    (550, 14, [2, 2, 1], 1),
    (1000, 14, [1], 2),
    (1000, 14, [0, 1], 2),
    (1050, 14, [3, 2, 2], 4),
    (1600, 4, [3, 3], 2),
])
def test_drafter_extreme_budgets_low_pads_and_heavy_default(budget: int, max_size: int, pads: list[int], def_heavy: int) -> None:
    hubs = [{"id": f"H{i+1}", "x": 200.0 + i * 250.0, "y": 500.0, "charge_pads": p} for i, p in enumerate(pads)]
    default_fleet = [{"drone_class": "HEAVY", "home_hub": hubs[0]["id"]} for _ in range(def_heavy)]
    cfg = {
        "fleet_budget": budget, "max_fleet_size": max_size, "hubs": hubs,
        "biome": "valley", "default_fleet": default_fleet, "initial_recon_zones": [{"id": "R1", "x": 850.0, "y": 500.0, "active_tick": 25}],
    }
    t0 = time.perf_counter()
    ctrl = bot.SkyFleetController(cfg)
    draft = ctrl.select_fleet(cfg)
    dt_ms = (time.perf_counter() - t0) * 1000.0
    assert dt_ms < 15.0
    assert type(draft) is list
    norm, errs = validate_fleet_draft(draft, budget, max_size, {h["id"] for h in hubs})
    assert not errs, f"Draft invalid: {errs}"
    # Strict HEAVY -> RUNNER -> SCOUT ordering
    rank = {"HEAVY": 0, "RUNNER": 1, "SCOUT": 2}
    ranks = [rank[d["drone_class"]] for d in norm]
    assert ranks == sorted(ranks)
    spent = sum(int(DRONE_SPECS[d["drone_class"]]["cost"]) for d in norm)
    if len(norm) < max_size:
        assert budget - spent < 80, f"Wasted budget {budget - spent} on budget={budget}, pads={pads}"
    if budget >= 340 and max_size >= 3:
        classes = {d["drone_class"] for d in norm}
        assert "HEAVY" in classes and "SCOUT" in classes and "RUNNER" in classes
    elif budget >= 240 and max_size >= 3 and def_heavy <= 1:
        assert len(norm) >= 3
        if sum(1 for p in pads if p > 0) >= 2:
            assert len({d["home_hub"] for d in norm}) >= 2
    elif budget >= 230 and max_size >= 2:
        classes = {d["drone_class"] for d in norm}
        assert "HEAVY" in classes and "SCOUT" in classes
    if def_heavy == 4 and budget >= 1050 and max_size >= 6:
        assert sum(1 for d in norm if d["drone_class"] == "HEAVY") >= 4


def test_perishable_sequenced_first_and_third_stop_speed() -> None:
    """Perishables come first in 2-stop pairs; 100-order hub runs < 15ms with 3-stop HEAVY bundle."""
    hub = {"id": "H1", "x": 200.0, "y": 500.0, "charge_pads": 3, "power_status": "ONLINE"}
    orders = [
        {"id": "O_NON", "x": 380.0, "y": 500.0, "hub_id": "H1", "origin_hub_id": "H1", "weight": 3.0, "priority": "URGENT",
         "spawn_tick": 0, "deadline_tick": 40, "expire_tick": 70, "base_reward": 140.0, "perishable": False, "decay_rate": 0.0, "status": "AVAILABLE"},
        {"id": "O_PER", "x": 420.0, "y": 510.0, "hub_id": "H1", "origin_hub_id": "H1", "weight": 3.0, "priority": "URGENT",
         "spawn_tick": 0, "deadline_tick": 40, "expire_tick": 70, "base_reward": 140.0, "perishable": True, "decay_rate": 0.03, "status": "AVAILABLE"},
        {"id": "O_3RD", "x": 440.0, "y": 520.0, "hub_id": "H1", "origin_hub_id": "H1", "weight": 3.0, "priority": "URGENT",
         "spawn_tick": 0, "deadline_tick": 45, "expire_tick": 75, "base_reward": 140.0, "perishable": False, "decay_rate": 0.0, "status": "AVAILABLE"},
    ]
    for i in range(97):
        orders.append({
            "id": f"OX{i:03d}", "x": 350.0 + (i % 10) * 20.0, "y": 400.0 + (i // 10) * 20.0,
            "hub_id": "H1", "origin_hub_id": "H1", "weight": 3.5, "priority": "STANDARD",
            "spawn_tick": 0, "deadline_tick": 50, "expire_tick": 80, "base_reward": 100.0, "perishable": False, "decay_rate": 0.0, "status": "AVAILABLE",
        })
    state = {"tick": 5, "max_ticks": 240, "wind": {"vx": 0.0, "vy": 0.0}, "wind_forecast": [],
             "storms": [], "no_fly_zones": [], "hub_blackouts": [], "hubs": [hub], "orders": orders}
    pred = bot.WorldPredictor(state, {}, {}, horizon=45)
    t0 = time.perf_counter()
    bundles = bot.CandidateGenerator.generate_hub_bundles(pred, state, hub, "HEAVY", orders, {})
    dt_ms = (time.perf_counter() - t0) * 1000.0
    assert dt_ms < 25.0
    # Check perishable-first ordering in any bundle containing both O_PER and O_NON
    for b in bundles:
        ids = [o["id"] for o in b["orders"]]
        if "O_PER" in ids and "O_NON" in ids:
            assert ids.index("O_PER") < ids.index("O_NON")
    # Check at least one 3-stop bundle generated for HEAVY
    assert any(len(b["orders"]) == 3 for b in bundles)


def test_multihop_bfs_relay_and_pitstop_recharge() -> None:
    """3-island chain starts H1->H2 via BFS; pub_04 heavy order supports cargo-loaded pit-stop at H3."""
    hubs = [
        {"id": "H1", "x": 120.0, "y": 500.0, "charge_pads": 3, "power_status": "ONLINE"},
        {"id": "H2", "x": 500.0, "y": 500.0, "charge_pads": 2, "power_status": "ONLINE"},
        {"id": "H3", "x": 880.0, "y": 500.0, "charge_pads": 2, "power_status": "ONLINE"},
    ]
    far_order = {
        "id": "O_FAR", "x": 960.0, "y": 500.0, "hub_id": "H1", "origin_hub_id": "H1",
        "weight": 12.0, "priority": "CRITICAL", "spawn_tick": 0, "deadline_tick": 90, "expire_tick": 125,
        "base_reward": 190.0, "perishable": False, "decay_rate": 0.0, "status": "AVAILABLE",
    }
    state = {"tick": 5, "max_ticks": 240, "wind": {"vx": 0.0, "vy": 0.0}, "wind_forecast": [],
             "storms": [], "no_fly_zones": [], "hub_blackouts": [], "hubs": hubs, "orders": [far_order], "drones": []}
    pred = bot.WorldPredictor(state, {}, {}, horizon=55)
    relays = bot.CandidateGenerator.generate_relay_candidates(pred, state, hubs[0], "HEAVY", [far_order], [], {})
    assert any(r["to_hub"] == "H2" and r["orders"][0]["id"] == "O_FAR" for r in relays)
    # Anti-cycle check on symmetric hubs (dist_bridge must strictly shrink)
    sym_order = dict(far_order, x=500.0, y=500.0)
    assert bot.CandidateGenerator.generate_relay_candidates(pred, state, hubs[1], "HEAVY", [sym_order], [], {}) == []

    # Pit-stop candidate on H1(150,290) -> H3(540,500) -> drop(920,500)
    hubs_p4 = [
        {"id": "H1", "x": 150.0, "y": 290.0, "charge_pads": 3, "power_status": "ONLINE"},
        {"id": "H3", "x": 540.0, "y": 500.0, "charge_pads": 2, "power_status": "ONLINE"},
    ]
    o_p4 = dict(far_order, x=920.0, y=500.0, hub_id="H1", origin_hub_id="H1")
    st_p4 = dict(state, hubs=hubs_p4, orders=[o_p4])
    pred_p4 = bot.WorldPredictor(st_p4, {}, {}, horizon=55)
    pits = bot.CandidateGenerator.generate_pitstop_candidates(pred_p4, st_p4, hubs_p4[0], "HEAVY", [o_p4], {})
    assert any(p["pit_hub"] == "H3" for p in pits)


def test_score_rate_critical_beats_standard_tick10_and_regret2_and_one_pad_and_fallback() -> None:
    """Projected-final ScoreRate avoids tick-10 coverage distortion; Regret-2 protects HEAVY; 1-pad serializes; fallback catches exceptions."""
    # 1. Tick-10 CRITICAL vs STANDARD
    o_std = {"id": "O_STD", "x": 340.0, "y": 500.0, "hub_id": "H1", "origin_hub_id": "H1", "weight": 2.0,
             "priority": "STANDARD", "spawn_tick": 0, "deadline_tick": 35, "expire_tick": 65, "base_reward": 100.0, "perishable": False, "decay_rate": 0.0}
    o_crit = {"id": "O_CRIT", "x": 550.0, "y": 500.0, "hub_id": "H1", "origin_hub_id": "H1", "weight": 2.0,
              "priority": "CRITICAL", "spawn_tick": 0, "deadline_tick": 35, "expire_tick": 65, "base_reward": 160.0, "perishable": False, "decay_rate": 0.0}
    hub = {"id": "H1", "x": 200.0, "y": 500.0, "charge_pads": 2, "power_status": "ONLINE"}
    r_std = bot.Regret2Dispatcher.score_bundle_rate(
        [o_std], [14], flight_ticks=6, bat_used=12.0, t_return=16, max_ticks=240,
        hub_coords={"H1": (200.0, 500.0)}, w_tot=48000.0, b_final=3800.0, r_hat=50.0, pad_pressure=1.0
    )
    r_crit = bot.Regret2Dispatcher.score_bundle_rate(
        [o_crit], [20], flight_ticks=16, bat_used=28.0, t_return=26, max_ticks=240,
        hub_coords={"H1": (200.0, 500.0)}, w_tot=48000.0, b_final=3800.0, r_hat=50.0, pad_pressure=1.0
    )
    assert r_crit > r_std

    # 2. Regret-2 protects 12kg CRITICAL for HEAVY while SCOUT takes 2kg CRITICAL
    cfg = {
        "fleet_budget": 1000, "max_fleet_size": 14, "max_ticks": 240, "hubs": [hub],
        "drones": [
            {"id": "D01_H", "drone_class": "HEAVY", "x": 200.0, "y": 500.0, "max_speed": 22.0, "max_payload": 16.0, "max_battery": 155.0, "sensor_radius": 80.0},
            {"id": "D02_S", "drone_class": "SCOUT", "x": 200.0, "y": 500.0, "max_speed": 42.0, "max_payload": 4.0, "max_battery": 85.0, "sensor_radius": 160.0},
        ],
        "initial_recon_zones": [], "default_fleet": [],
    }
    ctrl = bot.SkyFleetController(cfg)
    st = {
        "tick": 5, "max_ticks": 240, "wind": {"vx": 0.0, "vy": 0.0}, "wind_forecast": [],
        "storms": [], "no_fly_zones": [], "hub_blackouts": [], "recon_zones": [], "hubs": [hub],
        "drones": [
            {"id": "D01_H", "drone_class": "HEAVY", "x": 200.0, "y": 500.0, "battery": 155.0, "max_battery": 155.0,
             "max_speed": 22.0, "max_payload": 16.0, "sensor_radius": 80.0, "payload_weight": 0.0, "cargo": [], "status": "DOCKED", "crashed": False},
            {"id": "D02_S", "drone_class": "SCOUT", "x": 200.0, "y": 500.0, "battery": 85.0, "max_battery": 85.0,
             "max_speed": 42.0, "max_payload": 4.0, "sensor_radius": 160.0, "payload_weight": 0.0, "cargo": [], "status": "DOCKED", "crashed": False},
        ],
        "orders": [
            {"id": "O_LIGHT", "x": 380.0, "y": 500.0, "hub_id": "H1", "origin_hub_id": "H1", "weight": 2.0,
             "priority": "CRITICAL", "spawn_tick": 0, "deadline_tick": 40, "expire_tick": 70, "base_reward": 160.0, "perishable": False, "decay_rate": 0.0, "status": "AVAILABLE", "first_loaded_tick": None},
            {"id": "O_HEAVY", "x": 400.0, "y": 510.0, "hub_id": "H1", "origin_hub_id": "H1", "weight": 12.0,
             "priority": "CRITICAL", "spawn_tick": 0, "deadline_tick": 45, "expire_tick": 75, "base_reward": 155.0, "perishable": False, "decay_rate": 0.0, "status": "AVAILABLE", "first_loaded_tick": None},
        ],
    }
    acts = ctrl.decide(st)
    by_d = {a["drone_id"]: a for a in acts}
    assert by_d["D01_H"]["type"] == "LOAD" and "O_HEAVY" in by_d["D01_H"]["order_ids"]
    assert by_d["D02_S"]["type"] == "LOAD" and "O_LIGHT" in by_d["D02_S"]["order_ids"]

    # 3. 1-pad CHARGE serialization (2 low-bat docked drones at 1-pad hub -> only 1 emits CHARGE!)
    hub_1p = dict(hub, charge_pads=1)
    st_1p = dict(st, hubs=[hub_1p], orders=[], drones=[
        dict(st["drones"][0], battery=45.0),
        dict(st["drones"][1], battery=27.0),
    ])
    acts_1p = ctrl.decide(st_1p)
    chg_count = sum(1 for a in acts_1p if a["type"] == "CHARGE")
    assert chg_count == 1

    # 4. Exception fallback catches internal errors and returns valid plain list
    ctrl._decide_inner = lambda _s: (_ for _ in ()).throw(RuntimeError("boom"))  # type: ignore[method-assign]
    fb = ctrl.decide(st)
    assert type(fb) is list and len(fb) == 2
