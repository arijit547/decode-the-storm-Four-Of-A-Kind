"""Lean 7-map synthetic unseen private-style suite + 11-map benchmark & compliance harness."""

from __future__ import annotations

import argparse
import copy
import json
import math
import os
import random
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from run import _load_controller_class
from skyfleet.engine import SimulationEngine
from skyfleet.scoring import aggregate_round_scores
from skyfleet.security import validate_bot_source
from skyfleet.validator import validate_fleet_draft


def _gen_orders(
    rng: random.Random,
    count: int,
    hubs: list[dict[str, Any]],
    *,
    heavy_prob: float = 0.25,
    runner_prob: float = 0.30,
    perish_prob: float = 0.30,
    crit_prob: float = 0.22,
    urgent_prob: float = 0.35,
    mode: str = "local",
    max_ticks: int = 240,
) -> list[dict[str, Any]]:
    orders: list[dict[str, Any]] = []
    for i in range(1, count + 1):
        spawn = rng.randint(0, min(204, max_ticks - 35))
        if mode == "archipelago" and rng.random() < 0.45:
            if rng.random() < 0.55:
                oh = hubs[0]
                x = round(rng.uniform(760.0, 960.0), 1)
                y = round(rng.uniform(220.0, 780.0), 1)
            else:
                oh = hubs[-1]
                x = round(rng.uniform(40.0, 240.0), 1)
                y = round(rng.uniform(220.0, 780.0), 1)
            slack = rng.randint(36, 62)
        elif mode == "single_hub":
            oh = hubs[0]
            ang = rng.uniform(0.0, 2.0 * math.pi)
            rad = rng.uniform(120.0, 440.0)
            x = round(max(30.0, min(970.0, oh["x"] + rad * math.cos(ang))), 1)
            y = round(max(30.0, min(970.0, oh["y"] + rad * math.sin(ang))), 1)
            slack = rng.randint(24, 48)
        else:
            oh = rng.choice(hubs)
            ang = rng.uniform(0.0, 2.0 * math.pi)
            rad = rng.uniform(110.0, 410.0)
            x = round(max(25.0, min(975.0, oh["x"] + rad * math.cos(ang))), 1)
            y = round(max(25.0, min(975.0, oh["y"] + rad * math.sin(ang))), 1)
            slack = rng.randint(21, 46)

        r_w = rng.random()
        if r_w < heavy_prob:
            w = round(rng.uniform(8.0, 15.2), 1)
        elif r_w < heavy_prob + runner_prob:
            w = round(rng.uniform(4.2, 7.4), 1)
        else:
            w = round(rng.uniform(1.0, 3.9), 1)

        r_p = rng.random()
        if r_p < crit_prob:
            prio = "CRITICAL"
            base = round(rng.uniform(135.0, 205.0), 1)
        elif r_p < crit_prob + urgent_prob:
            prio = "URGENT"
            base = round(rng.uniform(105.0, 175.0), 1)
        else:
            prio = "STANDARD"
            base = round(rng.uniform(85.0, 145.0), 1)

        perish = rng.random() < perish_prob
        decay = round(rng.uniform(0.020, 0.035), 3) if perish else 0.0
        grace = rng.randint(18, 34)
        orders.append(
            {
                "id": f"O{i:03d}",
                "x": x,
                "y": y,
                "hub_id": oh["id"],
                "origin_hub_id": oh["id"],
                "weight": w,
                "priority": prio,
                "spawn_tick": spawn,
                "deadline_tick": spawn + slack,
                "expire_tick": spawn + slack + grace,
                "base_reward": base,
                "perishable": perish,
                "decay_rate": decay,
            }
        )
    orders.sort(key=lambda o: (o["spawn_tick"], o["id"]))
    return orders


def _gen_hidden(
    rng: random.Random,
    specs: list[tuple[str, str, int]],
    hubs: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    hmap = {h["id"]: h for h in hubs}
    out: list[dict[str, Any]] = []
    idx = 1
    for rz_id, origin_id, cnt in specs:
        oh = hmap[origin_id]
        for k in range(cnt):
            prio = "CRITICAL" if k % 2 == 0 else ("URGENT" if k % 3 != 0 else "STANDARD")
            w = round(rng.uniform(1.5, 6.8), 1)
            ang = rng.uniform(0.0, 2.0 * math.pi)
            rad = rng.uniform(130.0, 340.0)
            x = round(max(35.0, min(965.0, oh["x"] + rad * math.cos(ang))), 1)
            y = round(max(35.0, min(965.0, oh["y"] + rad * math.sin(ang))), 1)
            rel_d = rng.randint(25, 38)
            out.append(
                {
                    "id": f"HO{idx:03d}",
                    "recon_zone_id": rz_id,
                    "x": x,
                    "y": y,
                    "hub_id": origin_id,
                    "origin_hub_id": origin_id,
                    "weight": w,
                    "priority": prio,
                    "rel_deadline": rel_d,
                    "rel_expire": rel_d + rng.randint(22, 32),
                    "base_reward": round(rng.uniform(145.0, 215.0), 1),
                    "perishable": rng.random() < 0.35,
                    "decay_rate": round(rng.uniform(0.020, 0.030), 3),
                }
            )
            idx += 1
    return out


def build_synthetic_suite() -> list[dict[str, Any]]:
    """Return 7 deterministic unseen-style stress scenarios covering private-map traps."""
    suite: list[dict[str, Any]] = []

    # 1. Tight Budget (550 cr)
    rng = random.Random(101)
    hubs1 = [
        {"id": "H1", "name": "NW Hub", "x": 200.0, "y": 260.0, "charge_pads": 2},
        {"id": "H2", "name": "NE Hub", "x": 800.0, "y": 300.0, "charge_pads": 2},
        {"id": "H3", "name": "South Hub", "x": 500.0, "y": 780.0, "charge_pads": 1},
    ]
    suite.append(
        {
            "id": "syn_01_tight_budget",
            "name": "Tight Budget",
            "biome": "valley",
            "description": "Tight 550-credit budget with mixed cargo and blackout.",
            "seed": 101,
            "max_ticks": 240,
            "fleet_budget": 550,
            "max_fleet_size": 14,
            "default_fleet": [
                {"drone_class": "SCOUT", "home_hub": "H1"},
                {"drone_class": "RUNNER", "home_hub": "H2"},
                {"drone_class": "HEAVY", "home_hub": "H3"},
                {"drone_class": "RUNNER", "home_hub": "H1"},
                {"drone_class": "SCOUT", "home_hub": "H2"},
            ],
            "hubs": hubs1,
            "storms": [
                {
                    "id": "S1", "x": 500.0, "y": 480.0, "vx": 2.2, "vy": -1.5, "radius": 78.0,
                    "surges": [{"warn_tick": 80, "start_tick": 90, "end_tick": 135, "surge_radius": 110.0}],
                }
            ],
            "wind_schedule": [
                {"tick": 0, "vx": 8.0, "vy": -4.0},
                {"tick": 95, "vx": -12.0, "vy": 6.0},
                {"tick": 175, "vx": 9.0, "vy": 5.0},
            ],
            "no_fly_zones": [
                {"id": "NFZ-1", "x": 490.0, "y": 420.0, "radius": 80.0, "warn_tick": 55, "start_tick": 70, "end_tick": 140}
            ],
            "hub_blackouts": [
                {"id": "BO-1", "hub_id": "H1", "warn_tick": 85, "start_tick": 100, "end_tick": 140}
            ],
            "recon_zones": [
                {"id": "R1", "x": 780.0, "y": 760.0, "radius": 80.0, "active_tick": 25, "expire_tick": 185}
            ],
            "orders": _gen_orders(rng, 144, hubs1, heavy_prob=0.25, perish_prob=0.30),
            "hidden_orders": _gen_hidden(rng, [("R1", "H3", 6)], hubs1),
        }
    )

    # 2. Heavy Cargo Dominant (55% > 7.5 kg, default_fleet signals 4 HEAVY)
    rng = random.Random(202)
    hubs2 = [
        {"id": "H1", "name": "West Foundry", "x": 180.0, "y": 500.0, "charge_pads": 3},
        {"id": "H2", "name": "NE Depot", "x": 820.0, "y": 240.0, "charge_pads": 2},
        {"id": "H3", "name": "SE Depot", "x": 800.0, "y": 760.0, "charge_pads": 2},
    ]
    suite.append(
        {
            "id": "syn_02_heavy_cargo",
            "name": "Heavy Cargo",
            "biome": "mountain_frontier",
            "description": "55% heavy >7.5kg cargo testing HEAVY drafting & Regret-2 protection.",
            "seed": 202,
            "max_ticks": 240,
            "fleet_budget": 1050,
            "max_fleet_size": 14,
            "default_fleet": [
                {"drone_class": "HEAVY", "home_hub": "H1"},
                {"drone_class": "HEAVY", "home_hub": "H2"},
                {"drone_class": "HEAVY", "home_hub": "H3"},
                {"drone_class": "HEAVY", "home_hub": "H1"},
                {"drone_class": "RUNNER", "home_hub": "H2"},
                {"drone_class": "RUNNER", "home_hub": "H3"},
                {"drone_class": "RUNNER", "home_hub": "H1"},
                {"drone_class": "SCOUT", "home_hub": "H2"},
            ],
            "hubs": hubs2,
            "storms": [{"id": "S1", "x": 520.0, "y": 500.0, "vx": -2.0, "vy": 2.0, "radius": 80.0, "surges": []}],
            "wind_schedule": [
                {"tick": 0, "vx": -10.0, "vy": 3.0},
                {"tick": 110, "vx": 11.0, "vy": -7.0},
            ],
            "no_fly_zones": [
                {"id": "NFZ-1", "x": 500.0, "y": 380.0, "radius": 78.0, "warn_tick": 60, "start_tick": 75, "end_tick": 135}
            ],
            "hub_blackouts": [],
            "recon_zones": [
                {"id": "R1", "x": 480.0, "y": 820.0, "radius": 80.0, "active_tick": 20, "expire_tick": 180}
            ],
            "orders": _gen_orders(rng, 159, hubs2, heavy_prob=0.55, runner_prob=0.25, perish_prob=0.20),
            "hidden_orders": _gen_hidden(rng, [("R1", "H3", 6)], hubs2),
        }
    )

    # 3. Rotating Multi-Hub Blackouts & 4-Pad Scarcity (1-pad ping-pong stress)
    rng = random.Random(303)
    hubs3 = [
        {"id": "H1", "name": "Alpha", "x": 240.0, "y": 260.0, "charge_pads": 2},
        {"id": "H2", "name": "Beta", "x": 760.0, "y": 260.0, "charge_pads": 1},
        {"id": "H3", "name": "Gamma", "x": 500.0, "y": 760.0, "charge_pads": 1},
    ]
    suite.append(
        {
            "id": "syn_03_rotating_blackout",
            "name": "Rotating Blackout",
            "biome": "urban_night",
            "description": "4 total pads with 3 rotating blackouts and heavy cold-chain.",
            "seed": 303,
            "max_ticks": 240,
            "fleet_budget": 1000,
            "max_fleet_size": 14,
            "default_fleet": [
                {"drone_class": "SCOUT", "home_hub": "H1"},
                {"drone_class": "RUNNER", "home_hub": "H2"},
                {"drone_class": "HEAVY", "home_hub": "H3"},
                {"drone_class": "RUNNER", "home_hub": "H1"},
                {"drone_class": "SCOUT", "home_hub": "H2"},
                {"drone_class": "HEAVY", "home_hub": "H1"},
                {"drone_class": "RUNNER", "home_hub": "H3"},
                {"drone_class": "SCOUT", "home_hub": "H1"},
            ],
            "hubs": hubs3,
            "storms": [{"id": "S1", "x": 450.0, "y": 450.0, "vx": 2.4, "vy": 1.6, "radius": 76.0, "surges": []}],
            "wind_schedule": [
                {"tick": 0, "vx": 6.0, "vy": -8.0},
                {"tick": 80, "vx": -9.0, "vy": -5.0},
                {"tick": 160, "vx": 11.0, "vy": 6.0},
            ],
            "no_fly_zones": [
                {"id": "NFZ-1", "x": 500.0, "y": 460.0, "radius": 75.0, "warn_tick": 45, "start_tick": 60, "end_tick": 125}
            ],
            "hub_blackouts": [
                {"id": "BO-1", "hub_id": "H1", "warn_tick": 35, "start_tick": 50, "end_tick": 95},
                {"id": "BO-2", "hub_id": "H2", "warn_tick": 90, "start_tick": 105, "end_tick": 150},
                {"id": "BO-3", "hub_id": "H3", "warn_tick": 145, "start_tick": 160, "end_tick": 205},
            ],
            "recon_zones": [
                {"id": "R1", "x": 500.0, "y": 140.0, "radius": 80.0, "active_tick": 25, "expire_tick": 180}
            ],
            "orders": _gen_orders(rng, 149, hubs3, heavy_prob=0.18, runner_prob=0.32, perish_prob=0.52, crit_prob=0.35),
            "hidden_orders": _gen_hidden(rng, [("R1", "H1", 6)], hubs3),
        }
    )

    # 4. Multi-Recon (3 zones, 18 hidden orders)
    rng = random.Random(404)
    hubs4 = [
        {"id": "H1", "name": "NW", "x": 180.0, "y": 200.0, "charge_pads": 2},
        {"id": "H2", "name": "NE", "x": 820.0, "y": 200.0, "charge_pads": 2},
        {"id": "H3", "name": "SW", "x": 180.0, "y": 800.0, "charge_pads": 2},
        {"id": "H4", "name": "SE", "x": 820.0, "y": 800.0, "charge_pads": 2},
    ]
    suite.append(
        {
            "id": "syn_04_multi_recon",
            "name": "Multi Recon",
            "biome": "valley",
            "description": "3 recon zones unlocking 18 high-value hidden orders.",
            "seed": 404,
            "max_ticks": 240,
            "fleet_budget": 1050,
            "max_fleet_size": 14,
            "default_fleet": [
                {"drone_class": "SCOUT", "home_hub": "H1"},
                {"drone_class": "RUNNER", "home_hub": "H2"},
                {"drone_class": "HEAVY", "home_hub": "H3"},
                {"drone_class": "SCOUT", "home_hub": "H4"},
                {"drone_class": "RUNNER", "home_hub": "H1"},
                {"drone_class": "HEAVY", "home_hub": "H2"},
                {"drone_class": "SCOUT", "home_hub": "H3"},
                {"drone_class": "RUNNER", "home_hub": "H4"},
                {"drone_class": "SCOUT", "home_hub": "H1"},
            ],
            "hubs": hubs4,
            "storms": [
                {
                    "id": "S1", "x": 420.0, "y": 500.0, "vx": 2.6, "vy": -1.4, "radius": 80.0,
                    "surges": [{"warn_tick": 70, "start_tick": 80, "end_tick": 125, "surge_radius": 112.0}],
                }
            ],
            "wind_schedule": [
                {"tick": 0, "vx": 9.0, "vy": 4.0},
                {"tick": 100, "vx": -13.0, "vy": -6.0},
            ],
            "no_fly_zones": [
                {"id": "NFZ-1", "x": 380.0, "y": 380.0, "radius": 78.0, "warn_tick": 40, "start_tick": 55, "end_tick": 115},
                {"id": "NFZ-2", "x": 620.0, "y": 620.0, "radius": 78.0, "warn_tick": 120, "start_tick": 135, "end_tick": 195},
            ],
            "hub_blackouts": [],
            "recon_zones": [
                {"id": "R1", "x": 500.0, "y": 140.0, "radius": 85.0, "active_tick": 20, "expire_tick": 175},
                {"id": "R2", "x": 500.0, "y": 860.0, "radius": 85.0, "active_tick": 35, "expire_tick": 185},
                {"id": "R3", "x": 500.0, "y": 500.0, "radius": 85.0, "active_tick": 50, "expire_tick": 195},
            ],
            "orders": _gen_orders(rng, 152, hubs4, heavy_prob=0.22, perish_prob=0.35),
            "hidden_orders": _gen_hidden(rng, [("R1", "H2", 6), ("R2", "H3", 6), ("R3", "H1", 6)], hubs4),
        }
    )

    # 5. Archipelago 3-Island Relay Chain (unseen 5th biome!)
    rng = random.Random(505)
    hubs5 = [
        {"id": "H1", "name": "West Atoll", "x": 120.0, "y": 500.0, "charge_pads": 3},
        {"id": "H2", "name": "Midway Key", "x": 500.0, "y": 500.0, "charge_pads": 2},
        {"id": "H3", "name": "East Atoll", "x": 880.0, "y": 500.0, "charge_pads": 2},
    ]
    suite.append(
        {
            "id": "syn_05_archipelago_relay",
            "name": "Archipelago Relay",
            "biome": "archipelago",
            "description": "3-island chain requiring multi-hop relays and pit-stop charging.",
            "seed": 505,
            "max_ticks": 240,
            "fleet_budget": 1100,
            "max_fleet_size": 14,
            "default_fleet": [
                {"drone_class": "SCOUT", "home_hub": "H1"},
                {"drone_class": "RUNNER", "home_hub": "H2"},
                {"drone_class": "HEAVY", "home_hub": "H3"},
                {"drone_class": "RUNNER", "home_hub": "H1"},
                {"drone_class": "HEAVY", "home_hub": "H2"},
                {"drone_class": "SCOUT", "home_hub": "H3"},
                {"drone_class": "RUNNER", "home_hub": "H1"},
                {"drone_class": "SCOUT", "home_hub": "H2"},
                {"drone_class": "HEAVY", "home_hub": "H1"},
            ],
            "hubs": hubs5,
            "storms": [
                {
                    "id": "S1", "x": 680.0, "y": 300.0, "vx": -1.8, "vy": 2.5, "radius": 78.0,
                    "surges": [{"warn_tick": 75, "start_tick": 85, "end_tick": 135, "surge_radius": 110.0}],
                }
            ],
            "wind_schedule": [
                {"tick": 0, "vx": -14.0, "vy": 5.0},
                {"tick": 90, "vx": 15.0, "vy": -4.0},
                {"tick": 165, "vx": -12.0, "vy": -6.0},
            ],
            "no_fly_zones": [
                {"id": "NFZ-1", "x": 310.0, "y": 500.0, "radius": 72.0, "warn_tick": 55, "start_tick": 70, "end_tick": 130}
            ],
            "hub_blackouts": [
                {"id": "BO-1", "hub_id": "H2", "warn_tick": 105, "start_tick": 120, "end_tick": 155}
            ],
            "recon_zones": [
                {"id": "R1", "x": 880.0, "y": 170.0, "radius": 90.0, "active_tick": 25, "expire_tick": 185}
            ],
            "orders": _gen_orders(rng, 152, hubs5, heavy_prob=0.28, runner_prob=0.35, perish_prob=0.22, mode="archipelago"),
            "hidden_orders": _gen_hidden(rng, [("R1", "H3", 8)], hubs5),
        }
    )

    # 6. Peak 205-Order Dual Surging Storm & 22 u/t Gale (CPU & wind stress)
    rng = random.Random(606)
    hubs6 = [
        {"id": "H1", "name": "NW", "x": 200.0, "y": 220.0, "charge_pads": 3},
        {"id": "H2", "name": "NE", "x": 800.0, "y": 220.0, "charge_pads": 3},
        {"id": "H3", "name": "SW", "x": 200.0, "y": 780.0, "charge_pads": 2},
        {"id": "H4", "name": "SE", "x": 800.0, "y": 780.0, "charge_pads": 2},
    ]
    suite.append(
        {
            "id": "syn_06_205_order_storm",
            "name": "205-Order Gale Storm",
            "biome": "coastal_gale",
            "description": "Peak 205 orders, 2 surging storms, 2 NFZs, 22 u/t gale CPU stress.",
            "seed": 606,
            "max_ticks": 240,
            "fleet_budget": 1200,
            "max_fleet_size": 14,
            "default_fleet": [
                {"drone_class": "SCOUT", "home_hub": "H1"},
                {"drone_class": "RUNNER", "home_hub": "H2"},
                {"drone_class": "HEAVY", "home_hub": "H3"},
                {"drone_class": "SCOUT", "home_hub": "H4"},
                {"drone_class": "RUNNER", "home_hub": "H1"},
                {"drone_class": "HEAVY", "home_hub": "H2"},
                {"drone_class": "RUNNER", "home_hub": "H3"},
                {"drone_class": "SCOUT", "home_hub": "H4"},
                {"drone_class": "RUNNER", "home_hub": "H1"},
                {"drone_class": "SCOUT", "home_hub": "H2"},
                {"drone_class": "HEAVY", "home_hub": "H3"},
            ],
            "hubs": hubs6,
            "storms": [
                {
                    "id": "S1", "x": 380.0, "y": 400.0, "vx": 3.0, "vy": -2.0, "radius": 82.0,
                    "surges": [{"warn_tick": 55, "start_tick": 65, "end_tick": 115, "surge_radius": 116.0}],
                },
                {
                    "id": "S2", "x": 640.0, "y": 600.0, "vx": -2.6, "vy": 2.2, "radius": 80.0,
                    "surges": [{"warn_tick": 125, "start_tick": 135, "end_tick": 185, "surge_radius": 114.0}],
                },
            ],
            "wind_schedule": [
                {"tick": 0, "vx": 18.0, "vy": -12.5},
                {"tick": 70, "vx": -19.0, "vy": 11.0},
                {"tick": 145, "vx": 16.0, "vy": 15.0},
                {"tick": 200, "vx": -20.0, "vy": -9.0},
            ],
            "no_fly_zones": [
                {"id": "NFZ-1", "x": 500.0, "y": 480.0, "radius": 86.0, "warn_tick": 35, "start_tick": 50, "end_tick": 115},
                {"id": "NFZ-2", "x": 520.0, "y": 510.0, "radius": 82.0, "warn_tick": 130, "start_tick": 145, "end_tick": 210},
            ],
            "hub_blackouts": [
                {"id": "BO-1", "hub_id": "H2", "warn_tick": 80, "start_tick": 95, "end_tick": 135}
            ],
            "recon_zones": [
                {"id": "R1", "x": 500.0, "y": 140.0, "radius": 85.0, "active_tick": 25, "expire_tick": 190}
            ],
            "orders": _gen_orders(rng, 195, hubs6, heavy_prob=0.26, runner_prob=0.34, perish_prob=0.40),
            "hidden_orders": _gen_hidden(rng, [("R1", "H1", 10)], hubs6),
        }
    )

    # 7. Single-Hub Extreme Gale + All-Hubs Blackout
    rng = random.Random(707)
    hubs7 = [
        {"id": "H1", "name": "Central Citadel", "x": 500.0, "y": 500.0, "charge_pads": 4},
    ]
    suite.append(
        {
            "id": "syn_07_single_hub_gale",
            "name": "Single Hub Gale",
            "biome": "coastal_gale",
            "description": "Single hub with simultaneous all-hub blackout and 19 u/t gale.",
            "seed": 707,
            "max_ticks": 240,
            "fleet_budget": 900,
            "max_fleet_size": 14,
            "default_fleet": [
                {"drone_class": "SCOUT", "home_hub": "H1"},
                {"drone_class": "RUNNER", "home_hub": "H1"},
                {"drone_class": "HEAVY", "home_hub": "H1"},
                {"drone_class": "RUNNER", "home_hub": "H1"},
                {"drone_class": "SCOUT", "home_hub": "H1"},
                {"drone_class": "HEAVY", "home_hub": "H1"},
                {"drone_class": "RUNNER", "home_hub": "H1"},
                {"drone_class": "SCOUT", "home_hub": "H1"},
            ],
            "hubs": hubs7,
            "storms": [
                {
                    "id": "S1", "x": 320.0, "y": 320.0, "vx": 2.2, "vy": 1.8, "radius": 78.0,
                    "surges": [{"warn_tick": 65, "start_tick": 75, "end_tick": 120, "surge_radius": 106.0}],
                }
            ],
            "wind_schedule": [
                {"tick": 0, "vx": 15.0, "vy": -11.5},
                {"tick": 100, "vx": -16.0, "vy": 10.5},
            ],
            "no_fly_zones": [
                {"id": "NFZ-1", "x": 660.0, "y": 360.0, "radius": 78.0, "warn_tick": 50, "start_tick": 65, "end_tick": 135}
            ],
            "hub_blackouts": [
                {"id": "BO-1", "hub_id": "H1", "warn_tick": 90, "start_tick": 105, "end_tick": 135}
            ],
            "recon_zones": [
                {"id": "R1", "x": 850.0, "y": 780.0, "radius": 85.0, "active_tick": 20, "expire_tick": 180}
            ],
            "orders": _gen_orders(rng, 139, hubs7, heavy_prob=0.22, perish_prob=0.35, mode="single_hub"),
            "hidden_orders": _gen_hidden(rng, [("R1", "H1", 6)], hubs7),
        }
    )

    return suite


def _run_scenario_dict(controller_cls: type[Any], scenario: dict[str, Any], bot_mod: Any, load_cpu_ms: float) -> dict[str, Any]:
    engine_meta = SimulationEngine(scenario, record_replay=False)
    init_config = engine_meta.get_init_config()
    prev_mod = sys.modules.get("skyfleet_bot")
    if bot_mod is not None:
        sys.modules["skyfleet_bot"] = bot_mod
    try:
        t0_cpu = time.process_time()
        draft_ctrl = controller_cls(init_config)
        raw_draft = draft_ctrl.select_fleet(engine_meta.get_init_config()) if hasattr(draft_ctrl, "select_fleet") else None
        init_cpu_ms = load_cpu_ms + (time.process_time() - t0_cpu) * 1000.0

        validated_draft = None
        if raw_draft is not None:
            assert type(raw_draft) is list, f"select_fleet must return list or None, got {type(raw_draft)}"
            norm, errs = validate_fleet_draft(
                raw_draft,
                fleet_budget=engine_meta.fleet_budget,
                max_fleet_size=engine_meta.max_fleet_size,
                known_hub_ids={h["id"] for h in engine_meta.hubs},
            )
            assert not errs, f"Invalid fleet draft on {scenario['id']}: {errs}"
            validated_draft = norm

        engine = SimulationEngine(scenario, record_replay=False, fleet_draft=validated_draft)
        if validated_draft is not None:
            t1_cpu = time.process_time()
            ctrl = controller_cls(engine.get_init_config())
            init_cpu_ms += (time.process_time() - t1_cpu) * 1000.0
        else:
            ctrl = draft_ctrl

        cpu_total_ms = 0.0
        max_tick_ms = 0.0
        for _ in range(engine.max_ticks):
            obs = engine.get_observation()
            tc0 = time.process_time()
            tw0 = time.perf_counter()
            acts = ctrl.decide(obs)
            dt_w = (time.perf_counter() - tw0) * 1000.0
            dt_c = (time.process_time() - tc0) * 1000.0
            assert type(acts) is list, f"decide must return list, got {type(acts)}"
            cpu_total_ms += dt_c
            if dt_w > max_tick_ms:
                max_tick_ms = dt_w
            engine.step(acts)
    finally:
        if bot_mod is not None:
            if prev_mod is None:
                sys.modules.pop("skyfleet_bot", None)
            else:
                sys.modules["skyfleet_bot"] = prev_mod

    return {
        "scenario_id": engine.scenario_id,
        "score": engine.get_score(),
        "fleet": dict(engine.fleet_summary),
        "init_cpu_ms": round(init_cpu_ms, 2),
        "cpu_total_ms": round(cpu_total_ms, 2),
        "max_tick_ms": round(max_tick_ms, 2),
    }


def evaluate_bot(bot_path: Path, verbose: bool = True) -> dict[str, Any]:
    source = bot_path.read_text(encoding="utf-8-sig")
    ast_ok, ast_errs = validate_bot_source(source)
    assert ast_ok, f"AST security failed: {ast_errs}"

    cls, _, bot_mod, load_cpu_ms = _load_controller_class(bot_path, sandboxed=True, suppress_output=True)
    pub_paths = sorted((ROOT / "scenarios").glob("pub_*.json"))
    pub_scenarios = [json.loads(p.read_text(encoding="utf-8-sig")) for p in pub_paths]
    syn_scenarios = build_synthetic_suite()

    pub_results = [_run_scenario_dict(cls, sc, bot_mod, load_cpu_ms) for sc in pub_scenarios]
    syn_results = [_run_scenario_dict(cls, sc, bot_mod, load_cpu_ms) for sc in syn_scenarios]

    pub_agg = aggregate_round_scores([r["score"]["total_score"] for r in pub_results])
    syn_agg = aggregate_round_scores([r["score"]["total_score"] for r in syn_results])
    combined = round(0.70 * syn_agg["final_score"] + 0.30 * pub_agg["final_score"], 2)

    all_res = pub_results + syn_results
    tot_cr = sum(r["score"]["stats"]["crashed_drones"] for r in all_res)
    tot_nfz = sum(r["score"]["stats"]["nfz_violations"] for r in all_res)
    tot_inv = sum(r["score"]["stats"]["invalid_actions"] for r in all_res)
    max_cpu = max(r["cpu_total_ms"] for r in all_res)
    max_wall = max(r["max_tick_ms"] for r in all_res)
    max_init = max(r["init_cpu_ms"] for r in all_res)

    if verbose:
        print("\n" + "=" * 120)
        print(f"11-MAP BENCHMARK: {bot_path.name}")
        print("=" * 120)
        print(
            f"{'Scenario':<26} | {'Score':>7} | {'Val':>5} | {'SLA':>5} | {'Eff':>5} | {'Safe':>5} | "
            f"{'Early':>6} | {'Deliv':>7} | {'Rec':>3} | {'Cr':>2} | {'NFZ':>3} | {'Inv':>3} | {'CPU':>6} | {'MaxW':>5} | {'Fleet'}"
        )
        print("-" * 120)
        for grp_name, grp in [("PUBLIC (4)", pub_results), ("SYNTHETIC (7)", syn_results)]:
            for r in grp:
                sc = r["score"]
                c = sc["components"]
                st = sc["stats"]
                fl = r["fleet"]
                fstr = f"{fl['SCOUT']}/{fl['RUNNER']}/{fl['HEAVY']}(${fl['total_cost']})"
                print(
                    f"{r['scenario_id']:<26} | {sc['total_score']:>7.2f} | "
                    f"{c['delivery_value']:>5.1f} | {c['ontime_sla']:>5.1f} | "
                    f"{c['energy_efficiency']:>5.1f} | {c['fleet_safety']:>5.1f} | "
                    f"+{c['early_bonus']:>5.1f} | {st['delivered_orders']:>3}/{st['total_orders']:<3} | "
                    f"{st['recon_scanned']}/{st['recon_total']} | {st['crashed_drones']:>2} | "
                    f"{st['nfz_violations']:>3} | {st['invalid_actions']:>3} | "
                    f"{r['cpu_total_ms']:>6.1f} | {r['max_tick_ms']:>5.1f} | {fstr}"
                )
            agg = pub_agg if grp_name.startswith("PUB") else syn_agg
            print(f"  >> {grp_name}: Final={agg['final_score']:.2f} (Avg={agg['avg_score']:.2f}, Min={agg['min_score']:.2f})")
            print("-" * 120)
        print(
            f"COMBINED (0.7*Synth + 0.3*Pub) = {combined:.2f} | "
            f"Totals Cr={tot_cr} NFZ={tot_nfz} Inv={tot_inv} | "
            f"MaxInit={max_init:.1f}ms MaxCPU={max_cpu:.1f}ms MaxWall={max_wall:.1f}ms"
        )

    return {
        "public": pub_results,
        "synthetic": syn_results,
        "pub_agg": pub_agg,
        "syn_agg": syn_agg,
        "combined": combined,
        "totals": {"crashes": tot_cr, "nfz": tot_nfz, "invalid": tot_inv},
        "timing": {"max_init_cpu_ms": max_init, "max_cpu_ms": max_cpu, "max_wall_ms": max_wall},
    }


def _check_cross_process_determinism(bot_path: Path, scenario_path: Path) -> None:
    snippet = (
        "import hashlib, json, sys; from pathlib import Path; "
        f"sys.path.insert(0, {str(ROOT)!r}); "
        "from run import _load_controller_class, _run_single_scenario; "
        f"bp = Path({str(bot_path)!r}); sp = Path({str(scenario_path)!r}); "
        "cls, _, mod, lms = _load_controller_class(bp, sandboxed=True, suppress_output=True); "
        "r = _run_single_scenario(cls, sp, record_replay=True, bot_mod=mod, load_cpu_ms=lms, suppress_output=True); "
        "payload = json.dumps({'score': r['score'], 'events': r['replay']['events'], 'frames': r['replay']['frames']}, sort_keys=True); "
        "print(hashlib.sha256(payload.encode()).hexdigest())"
    )
    hashes = []
    for seed in ("1", "999"):
        env = dict(os.environ)
        env["PYTHONHASHSEED"] = seed
        out = subprocess.check_output([sys.executable, "-c", snippet], env=env, text=True).strip()
        hashes.append(out)
    assert hashes[0] == hashes[1], f"Cross-process PYTHONHASHSEED mismatch: {hashes[0]} != {hashes[1]}"


def _check_renamed_hubs_invariance(bot_path: Path) -> None:
    sc = json.loads((ROOT / "scenarios" / "pub_04_frontier_relay.json").read_text(encoding="utf-8-sig"))
    sc_ren = copy.deepcopy(sc)
    remap = {h["id"]: f"Z_{i + 10}" for i, h in enumerate(sc_ren["hubs"])}
    for h in sc_ren["hubs"]:
        h["id"] = remap[h["id"]]
    for d in sc_ren["default_fleet"]:
        d["home_hub"] = remap[d["home_hub"]]
    for b in sc_ren["hub_blackouts"]:
        b["hub_id"] = remap[b["hub_id"]]
    for o in sc_ren["orders"] + sc_ren["hidden_orders"]:
        o["hub_id"] = remap[o["hub_id"]]
        o["origin_hub_id"] = remap[o["origin_hub_id"]]

    cls, _, bot_mod, load_cpu_ms = _load_controller_class(bot_path, sandboxed=True, suppress_output=True)
    r1 = _run_scenario_dict(cls, sc, bot_mod, load_cpu_ms)
    r2 = _run_scenario_dict(cls, sc_ren, bot_mod, load_cpu_ms)
    assert abs(r1["score"]["total_score"] - r2["score"]["total_score"]) <= 1e-6, (
        f"Score changed when hubs renamed: {r1['score']['total_score']} vs {r2['score']['total_score']}"
    )


def test_synthetic_suite_and_11_map_benchmark() -> None:
    suite = build_synthetic_suite()
    assert len(suite) == 7
    ids = [s["id"] for s in suite]
    assert "syn_01_tight_budget" in ids
    assert "syn_05_archipelago_relay" in ids
    assert "syn_06_205_order_storm" in ids
    assert "syn_07_single_hub_gale" in ids
    assert len(suite[5]["orders"]) + len(suite[5]["hidden_orders"]) == 205

    bot_path = ROOT / "bot.py"
    res = evaluate_bot(bot_path, verbose=True)
    assert res["totals"]["crashes"] == 0, f"Safety failure: crashes={res['totals']['crashes']}"
    assert res["totals"]["nfz"] == 0, f"Safety failure: nfz={res['totals']['nfz']}"
    assert res["totals"]["invalid"] == 0, f"Safety failure: invalid={res['totals']['invalid']}"
    assert res["timing"]["max_init_cpu_ms"] <= 5000.0
    assert res["timing"]["max_cpu_ms"] <= 30000.0
    assert res["timing"]["max_wall_ms"] <= 2000.0


def test_cross_process_determinism_and_renamed_hubs() -> None:
    bot_path = ROOT / "bot.py"
    _check_cross_process_determinism(bot_path, ROOT / "scenarios" / "pub_02_gale_corridor.json")
    _check_renamed_hubs_invariance(bot_path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--bot", default="bot.py")
    args = parser.parse_args()
    bp = (ROOT / args.bot).resolve()
    evaluate_bot(bp, verbose=True)
    _check_cross_process_determinism(bp, ROOT / "scenarios" / "pub_02_gale_corridor.json")
    _check_renamed_hubs_invariance(bp)
    print("[PASS] Cross-process PYTHONHASHSEED determinism & renamed-hub invariance passed.")
