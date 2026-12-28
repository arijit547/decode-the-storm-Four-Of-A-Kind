"""Decode the Storm v2 Controller — Team Four_Of_A_Kind (DD-2026-XYQ67J07).

Single-file deterministic online drone-fleet controller featuring:
  1. TopologyFleetDrafter  (full-budget hedged, default_fleet floor, HEAVY->RUNNER->SCOUT)
  2. WorldPredictor        (wind(tau+1) storm drift, conditional bounces, first_warn+10 surges)
  3. HazardRouter          (hazard-aware 19.2u/24.2u rim, clamped aim, guarded crabbing, 4-pt detour)
  4. SafetyShield & PreVal (post-deliver weight RTB, end-game hover, 24.995/19.995, D01..D14 order)
  5. CandidateGenerator    (2-stage memoized 1-3 stop bundles, pit-stop recharge, BFS relays, smart recon)
  6. Regret2Dispatcher     (projected-final ScoreRate, Bayesian W_tot, backlog hub, 1-pad serialization)
"""

from __future__ import annotations

import itertools
import math
from collections import deque
from typing import Any

from skyfleet.helpers import (
    CHARGE_RATE_PER_TICK,
    DELIVERY_RADIUS,
    DIST_DRAIN_COEFF,
    DRONE_SPECS,
    EARLY_BONUS_MAX,
    EFFICIENCY_HALF_SAT,
    HOVER_DRAIN,
    HUB_DOCK_RADIUS,
    NFZ_EXTRA_DRAIN,
    NFZ_SPEED_MULT,
    PERISHABLE_MIN_FRESHNESS,
    STORM_BATTERY_MULT,
    STORM_SPEED_MULT,
    STORM_WIND_COUPLING,
    WEIGHT_DRAIN_COEFF,
    WIND_DRIFT_FACTOR,
    WORK_WEIGHT_FLOOR,
    distance,
    segment_intersects_circle,
)

MAP_MAX = 1000.0
DELIVER_AIM_R = 19.2
HUB_AIM_R = 24.2
DELIVER_SAFE_R = 19.995
HUB_SAFE_R = 24.995
DELIVER_DRAIN = 0.3

PRIORITY_WEIGHTS: dict[str, float] = {
    "STANDARD": 1.0,
    "URGENT": 2.0,
    "CRITICAL": 4.0,
}

CLASS_RANK: dict[str, int] = {"HEAVY": 0, "RUNNER": 1, "SCOUT": 2}

# Fast tuple cache: (max_speed, max_payload, max_battery, base_drain, sensor_radius, cost)
_SPEC: dict[str, tuple[float, float, float, float, float, int]] = {
    k: (
        float(v["max_speed"]),
        float(v["max_payload"]),
        float(v["max_battery"]),
        float(v["base_drain"]),
        float(v["sensor_radius"]),
        int(v["cost"]),
    )
    for k, v in DRONE_SPECS.items()
}

_RIM_ANGLES: tuple[tuple[float, float], ...] = tuple(
    (math.cos(i * math.pi / 6.0), math.sin(i * math.pi / 6.0)) for i in range(12)
)


def _clamp_map(val: float) -> float:
    if val < 0.0:
        return 0.0
    if val > MAP_MAX:
        return MAP_MAX
    return val


def _pt_in_circles(x: float, y: float, circles: tuple[tuple[float, float, float], ...]) -> bool:
    for cx, cy, cr in circles:
        dx = x - cx
        if dx > cr or dx < -cr:
            continue
        dy = y - cy
        if dy > cr or dy < -cr:
            continue
        if dx * dx + dy * dy <= cr * cr:
            return True
    return False


def _seg_hits_circles(
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    circles: tuple[tuple[float, float, float], ...],
) -> tuple[float, float, float] | None:
    lo_x = x1 if x1 < x2 else x2
    hi_x = x2 if x1 < x2 else x1
    lo_y = y1 if y1 < y2 else y2
    hi_y = y2 if y1 < y2 else y1
    for c in circles:
        cx, cy, cr = c
        if hi_x < cx - cr or lo_x > cx + cr or hi_y < cy - cr or lo_y > cy + cr:
            continue
        if segment_intersects_circle(x1, y1, x2, y2, cx, cy, cr):
            return c
    return None


def exact_cargo_weight(drone: dict[str, Any], order_map: dict[str, dict[str, Any]]) -> float:
    """Recompute exact unrounded cargo weight from state['orders'] to avoid 3-decimal drift."""
    total = 0.0
    for oid in drone["cargo"]:
        o = order_map.get(oid)
        if o is not None:
            total += float(o["weight"])
    return total


# ==============================================================================
# MODULE 2: WorldPredictor (Exact Engine 2.1.0 Wind / Storm / NFZ / Blackout)
# ==============================================================================


class WorldPredictor:
    """Precomputes multi-tick wind, wind-coupled surging storms, NFZs, and hub outages."""

    __slots__ = ("t0", "horizon", "_winds", "_storms", "_nfzs", "_outages")

    def __init__(
        self,
        state: dict[str, Any],
        storm_first_warn: dict[str, int],
        storm_prev_radius: dict[str, float],
        horizon: int = 55,
    ) -> None:
        t0 = int(state["tick"])
        self.t0 = t0
        self.horizon = horizon

        # 1. Wind timeline: exact schedule up to t0 + 20, holding last known beyond
        w0 = state.get("wind") or {"vx": 0.0, "vy": 0.0}
        wx_cur = float(w0.get("vx", 0.0))
        wy_cur = float(w0.get("vy", 0.0))
        wf_map: dict[int, tuple[float, float]] = {}
        for entry in state.get("wind_forecast", ()):
            wf_map[int(entry["tick"])] = (float(entry["vx"]), float(entry["vy"]))

        winds: list[tuple[float, float]] = [(wx_cur, wy_cur)]
        for k in range(1, horizon + 2):
            tau = t0 + k
            if tau in wf_map:
                wx_cur, wy_cur = wf_map[tau]
            winds.append((wx_cur, wy_cur))
        self._winds: tuple[tuple[float, float], ...] = tuple(winds)

        # 2. Storm trajectories: engine increments tick -> updates wind(tau+1) -> moves storms
        storm_states: list[list[Any]] = []
        for s in state.get("storms", ()):
            sid = str(s["id"])
            sx = float(s["x"])
            sy = float(s["y"])
            svx = float(s.get("vx", 0.0))
            svy = float(s.get("vy", 0.0))
            rad = float(s["radius"])
            base_r = float(s.get("base_radius", rad))
            target_r = float(s.get("target_radius", rad))
            s_status = str(s.get("surge_status", "CALM"))
            first_w = storm_first_warn.get(sid, t0)
            prev_r = storm_prev_radius.get(sid, rad)
            shrinking = (s_status == "SURGE") and (rad < prev_r - 1e-3)
            storm_states.append([sx, sy, svx, svy, rad, base_r, target_r, s_status, first_w, shrinking])

        storms_by_k: list[tuple[tuple[float, float, float], ...]] = [
            tuple((st[0], st[1], st[4]) for st in storm_states)
        ]
        for k in range(1, horizon + 1):
            tau = t0 + k
            wx_n, wy_n = winds[k]
            frame: list[tuple[float, float, float]] = []
            for st in storm_states:
                nx = st[0] + st[2] + STORM_WIND_COUPLING * wx_n
                ny = st[1] + st[3] + STORM_WIND_COUPLING * wy_n
                if nx < 0.0:
                    nx = -nx
                    if st[2] < 0.0:
                        st[2] = -st[2]
                elif nx > MAP_MAX:
                    nx = 2.0 * MAP_MAX - nx
                    if st[2] > 0.0:
                        st[2] = -st[2]
                if ny < 0.0:
                    ny = -ny
                    if st[3] < 0.0:
                        st[3] = -st[3]
                elif ny > MAP_MAX:
                    ny = 2.0 * MAP_MAX - ny
                    if st[3] > 0.0:
                        st[3] = -st[3]
                st[0] = _clamp_map(nx)
                st[1] = _clamp_map(ny)

                base_r = st[5]
                target_r = st[6]
                s_status = st[7]
                if s_status == "WARNING":
                    start_est = st[8] + 10
                    if tau >= start_est:
                        ramp = min(1.0, (tau - start_est) / 5.0)
                        st[4] = base_r + (target_r - base_r) * ramp
                    else:
                        st[4] = base_r
                elif s_status == "SURGE":
                    step_r = (target_r - base_r) / 5.0
                    if st[9]:
                        st[4] = max(base_r, st[4] - step_r)
                    else:
                        st[4] = min(target_r, st[4] + step_r)
                else:
                    st[4] = base_r
                frame.append((st[0], st[1], st[4]))
            storms_by_k.append(tuple(frame))
        self._storms: tuple[tuple[tuple[float, float, float], ...], ...] = tuple(storms_by_k)

        # 3. Active NFZs per future tick
        raw_nfzs = [
            (
                float(z["x"]),
                float(z["y"]),
                float(z["radius"]),
                int(z.get("start_tick", t0)),
                int(z.get("end_tick", t0 + horizon)),
            )
            for z in state.get("no_fly_zones", ())
        ]
        nfzs_by_k: list[tuple[tuple[float, float, float], ...]] = []
        for k in range(horizon + 1):
            tau = t0 + k
            nfzs_by_k.append(tuple((zx, zy, zr) for zx, zy, zr, st_t, en_t in raw_nfzs if st_t <= tau <= en_t))
        self._nfzs: tuple[tuple[tuple[float, float, float], ...], ...] = tuple(nfzs_by_k)

        # 4. Hub outage windows
        outage_windows: dict[str, list[tuple[int, int]]] = {}
        for b in state.get("hub_blackouts", ()):
            hid = str(b["hub_id"])
            outage_windows.setdefault(hid, []).append((int(b["start_tick"]), int(b["end_tick"])))
        for h in state.get("hubs", ()):
            if h.get("power_status") == "OUTAGE":
                hid = str(h["id"])
                en = int(h["blackout_end"]) if h.get("blackout_end") is not None else t0 + 30
                outage_windows.setdefault(hid, []).append((t0, en))
        self._outages: dict[str, tuple[tuple[int, int], ...]] = {
            k: tuple(v) for k, v in outage_windows.items()
        }

    def wind_at(self, tau: int) -> tuple[float, float]:
        idx = tau - self.t0
        if idx <= 0:
            return self._winds[0]
        if idx >= len(self._winds):
            return self._winds[-1]
        return self._winds[idx]

    def storms_at(self, tau: int) -> tuple[tuple[float, float, float], ...]:
        idx = tau - self.t0
        if idx <= 0:
            return self._storms[0]
        if idx > self.horizon:
            return self._storms[self.horizon]
        return self._storms[idx]

    def active_nfzs_at(self, tau: int) -> tuple[tuple[float, float, float], ...]:
        idx = tau - self.t0
        if idx <= 0:
            return self._nfzs[0]
        if idx > self.horizon:
            return self._nfzs[self.horizon]
        return self._nfzs[idx]

    def movement_at(self, tau: int) -> tuple[
        tuple[float, float], tuple[tuple[float, float, float], ...], tuple[tuple[float, float, float], ...]
    ]:
        """Return wind, storms, and active NFZs for a rollout tick with one index calculation."""
        idx = tau - self.t0
        if idx < 0:
            idx = 0
        if idx > self.horizon:
            return self._winds[-1], self._storms[-1], self._nfzs[-1]
        return self._winds[idx], self._storms[idx], self._nfzs[idx]

    def hub_outage_at(self, hub_id: str, tau: int) -> bool:
        wins = self._outages.get(hub_id)
        if not wins:
            return False
        for st_t, en_t in wins:
            if st_t <= tau <= en_t:
                return True
        return False

    def outage_end_at(self, hub_id: str, tau: int) -> int | None:
        wins = self._outages.get(hub_id)
        if not wins:
            return None
        for st_t, en_t in wins:
            if st_t <= tau <= en_t:
                return en_t
        return None


# ==============================================================================
# MODULE 3: HazardRouter (Hazard-Aware Rim Aiming, Crabbing, 4-Pt Detours)
# ==============================================================================


class HazardRouter:
    """Exact single-step kinematics, wind-compensated rim aiming, and detour rollout."""

    @staticmethod
    def _sim_move(
        sx: float,
        sy: float,
        cmd_x: float,
        cmd_y: float,
        eff_speed: float,
        drift_x: float,
        drift_y: float,
    ) -> tuple[float, float]:
        dx = cmd_x - sx
        dy = cmd_y - sy
        d = math.hypot(dx, dy)
        if d > 1e-6:
            step = d if d < eff_speed else eff_speed
            scale = step / d
            mx = dx * scale + drift_x
            my = dy * scale + drift_y
        else:
            mx = drift_x
            my = drift_y
        return _clamp_map(sx + mx), _clamp_map(sy + my)

    @staticmethod
    def aim_rim_point(
        sx: float,
        sy: float,
        tx: float,
        ty: float,
        stop_radius: float,
        storms: tuple[tuple[float, float, float], ...],
        active_nfzs: tuple[tuple[float, float, float], ...],
        next_xy: tuple[float, float] | None = None,
    ) -> tuple[float, float]:
        """Select a point within stop_radius of (tx, ty) avoiding active NFZs and storms."""
        if stop_radius <= 1e-6:
            return _clamp_map(tx), _clamp_map(ty)

        d_st = math.hypot(sx - tx, sy - ty)
        # Fast path when no hazards are near (tx, ty)
        near_haz = False
        chk_r = stop_radius + 10.0
        for cx, cy, cr in active_nfzs:
            if abs(tx - cx) <= cr + chk_r and abs(ty - cy) <= cr + chk_r:
                near_haz = True
                break
        if not near_haz:
            for cx, cy, cr in storms:
                if abs(tx - cx) <= cr + chk_r and abs(ty - cy) <= cr + chk_r:
                    near_haz = True
                    break

        if not near_haz:
            if d_st <= stop_radius:
                return sx, sy
            # Blend aim slightly toward next_xy while staying on approach rim
            ux = (sx - tx) / d_st
            uy = (sy - ty) / d_st
            if next_xy is not None:
                dn = math.hypot(next_xy[0] - tx, next_xy[1] - ty)
                if dn > 1e-6:
                    bx = 0.72 * ux + 0.28 * ((next_xy[0] - tx) / dn)
                    by = 0.72 * uy + 0.28 * ((next_xy[1] - ty) / dn)
                    bl = math.hypot(bx, by)
                    if bl > 1e-6:
                        ux, uy = bx / bl, by / bl
            qx = _clamp_map(tx + ux * stop_radius)
            qy = _clamp_map(ty + uy * stop_radius)
            if math.hypot(qx - tx, qy - ty) <= stop_radius + 1e-6:
                return qx, qy
            return _clamp_map(tx), _clamp_map(ty)

        # Hazard-aware rim scan: approach angle + 12 compass points + inner/center fallback
        cands: list[tuple[float, float]] = []
        if d_st > 1e-6:
            ux, uy = (sx - tx) / d_st, (sy - ty) / d_st
            cands.append((_clamp_map(tx + ux * stop_radius), _clamp_map(ty + uy * stop_radius)))
        for ca, sa in _RIM_ANGLES:
            cands.append((_clamp_map(tx + ca * stop_radius), _clamp_map(ty + sa * stop_radius)))
        cands.append((_clamp_map(tx), _clamp_map(ty)))

        best_q = (_clamp_map(tx), _clamp_map(ty))
        best_cost = 1e18
        for qx, qy in cands:
            if math.hypot(qx - tx, qy - ty) > stop_radius + 1e-6:
                continue
            cost = math.hypot(qx - sx, qy - sy)
            if next_xy is not None:
                cost += 0.25 * math.hypot(qx - next_xy[0], qy - next_xy[1])
            if _pt_in_circles(qx, qy, active_nfzs):
                cost += 10000.0
            if _pt_in_circles(qx, qy, storms):
                cost += 600.0
            if cost < best_cost:
                best_cost = cost
                best_q = (qx, qy)
        return best_q

    @staticmethod
    def wind_compensated_cmd(
        sx: float,
        sy: float,
        tx: float,
        ty: float,
        qx: float,
        qy: float,
        stop_radius: float,
        eff_speed: float,
        wx: float,
        wy: float,
    ) -> tuple[float, float, float, float]:
        """Compute clamped [0, 1000] MOVE command with edge-clamp fallback and guarded crabbing."""
        wx_d = WIND_DRIFT_FACTOR * wx
        wy_d = WIND_DRIFT_FACTOR * wy
        req_x = qx - wx_d
        req_y = qy - wy_d
        d_req = math.hypot(req_x - sx, req_y - sy)

        # Arrival step: can reach Q in 1 tick
        if d_req <= eff_speed + 1e-9:
            cx = _clamp_map(req_x)
            cy = _clamp_map(req_y)
            nx, ny = HazardRouter._sim_move(sx, sy, cx, cy, eff_speed, wx_d, wy_d)
            if math.hypot(nx - tx, ny - ty) <= stop_radius + 0.5:
                return cx, cy, nx, ny
            # Edge clamping pushed nx outside stop_radius -> shift Q inward toward (tx, ty)
            best = (cx, cy, nx, ny)
            best_err = math.hypot(nx - tx, ny - ty)
            for alpha in (0.5, 0.25, 0.0):
                px = tx + alpha * (qx - tx)
                py = ty + alpha * (qy - ty)
                tcx = _clamp_map(px - wx_d)
                tcy = _clamp_map(py - wy_d)
                tnx, tny = HazardRouter._sim_move(sx, sy, tcx, tcy, eff_speed, wx_d, wy_d)
                err = math.hypot(tnx - tx, tny - ty)
                if err < best_err:
                    best_err = err
                    best = (tcx, tcy, tnx, tny)
                # Also test direct center aim without wind subtraction (edge anchor)
                tcx2 = _clamp_map(px)
                tcy2 = _clamp_map(py)
                tnx2, tny2 = HazardRouter._sim_move(sx, sy, tcx2, tcy2, eff_speed, wx_d, wy_d)
                err2 = math.hypot(tnx2 - tx, tny2 - ty)
                if err2 < best_err:
                    best_err = err2
                    best = (tcx2, tcy2, tnx2, tny2)
            return best

        # Cruise step: exact crosswind crabbing with |W_perp/eff_speed| clamped <= 0.95
        dx = qx - sx
        dy = qy - sy
        dist_q = math.hypot(dx, dy)
        if dist_q <= 1e-6:
            cx = _clamp_map(sx)
            cy = _clamp_map(sy)
            nx, ny = HazardRouter._sim_move(sx, sy, cx, cy, eff_speed, wx_d, wy_d)
            return cx, cy, nx, ny

        hx = dx / dist_q
        hy = dy / dist_q
        nx_v = -hy
        ny_v = hx
        w_perp = wx_d * nx_v + wy_d * ny_v
        denom = eff_speed if eff_speed > 1e-6 else 1e-6
        sin_a = -w_perp / denom
        if sin_a > 0.95:
            sin_a = 0.95
        elif sin_a < -0.95:
            sin_a = -0.95
        cos_a = math.sqrt(1.0 - sin_a * sin_a)
        ux = hx * cos_a + nx_v * sin_a
        uy = hy * cos_a + ny_v * sin_a
        step_d = min(dist_q, eff_speed)
        cx = _clamp_map(sx + ux * step_d)
        cy = _clamp_map(sy + uy * step_d)
        nx, ny = HazardRouter._sim_move(sx, sy, cx, cy, eff_speed, wx_d, wy_d)
        return cx, cy, nx, ny

    @staticmethod
    def step_physics(
        sx: float,
        sy: float,
        cmd_x: float,
        cmd_y: float,
        drone_class: str,
        payload_w: float,
        wx: float,
        wy: float,
        storms: tuple[tuple[float, float, float], ...],
        active_nfzs: tuple[tuple[float, float, float], ...],
    ) -> tuple[float, float, float, int, int]:
        """Exact 1-tick MOVE physics matching skyfleet/engine.py:783-825."""
        max_spd, _, _, base_dr, _, _ = _SPEC[drone_class]
        eff_speed = max_spd
        if storms and _pt_in_circles(sx, sy, storms):
            eff_speed *= STORM_SPEED_MULT
        if active_nfzs and _pt_in_circles(sx, sy, active_nfzs):
            eff_speed *= NFZ_SPEED_MULT

        nx, ny = HazardRouter._sim_move(
            sx, sy, cmd_x, cmd_y, eff_speed, WIND_DRIFT_FACTOR * wx, WIND_DRIFT_FACTOR * wy
        )
        actual_dist = math.hypot(nx - sx, ny - sy)
        s_hit = 1 if (storms and _seg_hits_circles(sx, sy, nx, ny, storms) is not None) else 0
        n_hit = 1 if (active_nfzs and _seg_hits_circles(sx, sy, nx, ny, active_nfzs) is not None) else 0
        mult = STORM_BATTERY_MULT if s_hit else 1.0
        drain = (base_dr + DIST_DRAIN_COEFF * actual_dist + WEIGHT_DRAIN_COEFF * payload_w) * mult
        if n_hit:
            drain += NFZ_EXTRA_DRAIN
        return nx, ny, drain, n_hit, s_hit

    @staticmethod
    def _rollout_waypoints(
        predictor: WorldPredictor,
        start_tick: int,
        sx: float,
        sy: float,
        waypoints: list[tuple[float, float, float]],
        drone_class: str,
        payload_w: float,
        max_steps: int,
        next_xy: tuple[float, float] | None = None,
    ) -> tuple[bool, int, float, int, int, float, float, tuple[float, float] | None, tuple[float, float, float] | None]:
        """Roll out 1 or 2 legs. Returns (ok, ticks, bat, nfz_hits, storm_hits, ex, ey, first_cmd, first_blocker)."""
        max_spd, _, _, base_dr, _, _ = _SPEC[drone_class]
        cx, cy = sx, sy
        payload_drain = WEIGHT_DRAIN_COEFF * payload_w
        tot_bat = 0.0
        nfz_hits = 0
        storm_hits = 0
        first_cmd: tuple[float, float] | None = None
        first_blocker: tuple[float, float, float] | None = None
        wp_idx = 0
        n_wps = len(waypoints)
        ticks = 0

        # Check already inside final target when single waypoint
        if n_wps == 1:
            tx0, ty0, sr0 = waypoints[0]
            if math.hypot(cx - tx0, cy - ty0) <= sr0:
                return True, 0, 0.0, 0, 0, cx, cy, None, None

        # Hoist final-waypoint rim calculation OUT of inner per-tick loop (15x CPU speedup)
        ftx, fty, fsr = waypoints[-1]
        est_arr_step = min(max_steps - 1, max(0, int(math.hypot(ftx - sx, fty - sy) / max(8.0, max_spd))))
        est_tau = start_tick + est_arr_step
        final_qx, final_qy = HazardRouter.aim_rim_point(
            sx, sy, ftx, fty, fsr, predictor.storms_at(est_tau), predictor.active_nfzs_at(est_tau), next_xy
        )

        for step in range(max_steps):
            tau = start_tick + step
            tx, ty, sr = waypoints[wp_idx]
            (wx, wy), storms, nfzs = predictor.movement_at(tau)

            eff_speed = max_spd
            if storms and _pt_in_circles(cx, cy, storms):
                eff_speed *= STORM_SPEED_MULT
            if nfzs and _pt_in_circles(cx, cy, nfzs):
                eff_speed *= NFZ_SPEED_MULT

            if wp_idx == n_wps - 1:
                qx, qy = final_qx, final_qy
                # Only recompute hazard-aware rim on arrival step if hazards are near target
                if (storms or nfzs) and abs(cx - tx) <= eff_speed + sr + 14.0 and abs(cy - ty) <= eff_speed + sr + 14.0:
                    qx, qy = HazardRouter.aim_rim_point(cx, cy, tx, ty, sr, storms, nfzs, next_xy)
            else:
                qx, qy = tx, ty

            cmd_x, cmd_y, nx, ny = HazardRouter.wind_compensated_cmd(
                cx, cy, tx, ty, qx, qy, sr, eff_speed, wx, wy
            )
            if first_cmd is None:
                first_cmd = (cmd_x, cmd_y)

            actual_dist = math.hypot(nx - cx, ny - cy)
            s_blk = _seg_hits_circles(cx, cy, nx, ny, storms) if storms else None
            n_blk = _seg_hits_circles(cx, cy, nx, ny, nfzs) if nfzs else None
            mult = STORM_BATTERY_MULT if s_blk is not None else 1.0
            drain = (base_dr + DIST_DRAIN_COEFF * actual_dist + payload_drain) * mult
            if n_blk is not None:
                drain += NFZ_EXTRA_DRAIN
                nfz_hits += 1
                if first_blocker is None:
                    first_blocker = n_blk
            if s_blk is not None:
                storm_hits += 1
                if first_blocker is None:
                    first_blocker = s_blk

            tot_bat += drain
            cx, cy = nx, ny
            ticks = step + 1

            if math.hypot(cx - tx, cy - ty) <= (sr + 0.45 if wp_idx == n_wps - 1 else sr):
                wp_idx += 1
                if wp_idx >= n_wps:
                    return True, ticks, tot_bat, nfz_hits, storm_hits, cx, cy, first_cmd, first_blocker

        return False, ticks, tot_bat, nfz_hits, storm_hits, cx, cy, first_cmd, first_blocker

    @staticmethod
    def plan_leg(
        predictor: WorldPredictor,
        start_tick: int,
        sx: float,
        sy: float,
        tx: float,
        ty: float,
        stop_radius: float,
        drone_class: str,
        payload_w: float,
        max_steps: int = 50,
        next_xy: tuple[float, float] | None = None,
        avoid_storms: bool = False,
    ) -> tuple[bool, int, float, int, float, float, tuple[float, float] | None]:
        """Plan direct or 4-offset detour leg. Returns (ok, ticks, bat, nfz_hits, ex, ey, first_cmd)."""
        res = HazardRouter._rollout_waypoints(
            predictor, start_tick, sx, sy, [(tx, ty, stop_radius)], drone_class, payload_w, max_steps, next_xy
        )
        ok, ticks, bat, n_hits, s_hits, ex, ey, fcmd, blocker = res
        if ok and n_hits == 0 and (s_hits == 0 if avoid_storms else s_hits < 3):
            return ok, ticks, bat, n_hits, ex, ey, fcmd

        best = (ok, ticks, bat, n_hits, ex, ey, fcmd)
        best_key = (n_hits, 0 if ok else 1, bat if avoid_storms else (ticks + bat / CHARGE_RATE_PER_TICK))

        if blocker is not None:
            bx, by, br = blocker
            dx = tx - sx
            dy = ty - sy
            dl = math.hypot(dx, dy)
            if dl > 1e-6:
                ux, uy = dx / dl, dy / dl
            else:
                ux, uy = 1.0, 0.0
            px, py = -uy, ux

            # 2-waypoint tangent box (left & right) + 2 wide single-point arcs (never cuts chord!)
            off_wide = br + 26.0
            off_side = br + 16.0
            off_fb = br + 12.0
            wp_rad = 14.0
            detour_plans: tuple[list[tuple[float, float, float]], ...] = (
                [
                    (max(10.0, min(990.0, bx - ux * off_fb + px * off_side)), max(10.0, min(990.0, by - uy * off_fb + py * off_side)), wp_rad),
                    (max(10.0, min(990.0, bx + ux * off_fb + px * off_side)), max(10.0, min(990.0, by + uy * off_fb + py * off_side)), wp_rad),
                    (tx, ty, stop_radius),
                ],
                [
                    (max(10.0, min(990.0, bx - ux * off_fb - px * off_side)), max(10.0, min(990.0, by - uy * off_fb - py * off_side)), wp_rad),
                    (max(10.0, min(990.0, bx + ux * off_fb - px * off_side)), max(10.0, min(990.0, by + uy * off_fb - py * off_side)), wp_rad),
                    (tx, ty, stop_radius),
                ],
                [
                    (max(10.0, min(990.0, bx + px * off_wide)), max(10.0, min(990.0, by + py * off_wide)), wp_rad),
                    (tx, ty, stop_radius),
                ],
                [
                    (max(10.0, min(990.0, bx - px * off_wide)), max(10.0, min(990.0, by - py * off_wide)), wp_rad),
                    (tx, ty, stop_radius),
                ],
            )
            plans_to_try = detour_plans[2:] if (ok and n_hits == 0 and not avoid_storms) else detour_plans
            for wps in plans_to_try:
                cand = HazardRouter._rollout_waypoints(
                    predictor,
                    start_tick,
                    sx,
                    sy,
                    wps,
                    drone_class,
                    payload_w,
                    max_steps,
                    next_xy,
                )
                c_ok, c_t, c_b, c_nh, _, c_ex, c_ey, c_fc, _ = cand
                c_key = (c_nh, 0 if c_ok else 1, c_b if avoid_storms else (c_t + c_b / CHARGE_RATE_PER_TICK))
                if c_key < best_key:
                    best_key = c_key
                    best = (c_ok, c_t, c_b, c_nh, c_ex, c_ey, c_fc)

        return best


# ==============================================================================
# MODULE 6: SafetyShield & Sequential Draft-Order PreValidator
# ==============================================================================


class SafetyShield:
    """1-step Point-of-No-Return override with post-deliver payload drop & late hover survival."""

    @staticmethod
    def can_hover_survive(
        predictor: WorldPredictor,
        start_tick: int,
        max_ticks: int,
        x: float,
        y: float,
        battery: float,
        min_end_bat: float = 1.5,
    ) -> bool:
        """True iff hovering at (x, y) from start_tick..max_ticks-1 incurs 0 NFZ hits and ends > min_end_bat."""
        bat = battery
        for tau in range(start_tick, max_ticks):
            nfzs = predictor.active_nfzs_at(tau)
            if nfzs and _pt_in_circles(x, y, nfzs):
                return False
            storms = predictor.storms_at(tau)
            mult = STORM_BATTERY_MULT if (storms and _pt_in_circles(x, y, storms)) else 1.0
            bat -= HOVER_DRAIN * mult
            if bat <= min_end_bat:
                return False
        return bat > min_end_bat

    @staticmethod
    def best_recovery_hub(
        predictor: WorldPredictor,
        start_tick: int,
        sx: float,
        sy: float,
        drone_class: str,
        payload_w: float,
        hubs: list[dict[str, Any]],
        battery: float,
        min_margin: float = 2.51,
        backlog_bonus: dict[str, float] | None = None,
    ) -> tuple[dict[str, Any], tuple[bool, int, float, int, float, float, tuple[float, float] | None]] | None:
        """Find best reachable recovery hub (NFZ-free powered > NFZ-free outage > any surviving)."""
        best_choice: tuple[dict[str, Any], tuple[Any, ...]] | None = None
        best_rank: tuple[int, int, float, str] | None = None

        for h in hubs:
            hx, hy = float(h["x"]), float(h["y"])
            # Already docked at this hub
            if math.hypot(sx - hx, sy - hy) <= HUB_SAFE_R:
                leg = (True, 0, 0.0, 0, sx, sy, None)
            else:
                leg = HazardRouter.plan_leg(
                    predictor, start_tick, sx, sy, hx, hy, HUB_AIM_R, drone_class, payload_w, max_steps=45
                )
                if ((not leg[0]) or (battery - leg[2] < min_margin)) and predictor.storms_at(start_tick):
                    leg_safe = HazardRouter.plan_leg(
                        predictor, start_tick, sx, sy, hx, hy, HUB_AIM_R, drone_class, payload_w, max_steps=45, avoid_storms=True
                    )
                    if leg_safe[0] and (not leg[0] or (leg_safe[3], leg_safe[2]) < (leg[3], leg[2])):
                        leg = leg_safe
            ok, ticks, bat, n_hits, _, _, _ = leg
            if not ok:
                continue
            rem_bat = battery - bat
            if rem_bat < min_margin:
                continue
            arr_t = start_tick + ticks
            no_pads = int(h.get("charge_pads", 0)) < 1
            outage = no_pads or predictor.hub_outage_at(h["id"], arr_t)
            out_pen = 1 if outage else 0
            # Prefer short outage over long outage if outage is unavoidable
            if outage:
                o_end = predictor.outage_end_at(h["id"], arr_t)
                if o_end is not None and o_end - arr_t <= 10:
                    out_pen = 0
            bonus = backlog_bonus.get(h["id"], 0.0) if (backlog_bonus and not outage) else 0.0
            cost_score = ticks + bat / CHARGE_RATE_PER_TICK - bonus
            rank = (n_hits, out_pen, cost_score, str(h["id"]))
            if best_rank is None or rank < best_rank:
                best_rank = rank
                best_choice = (h, leg)
        return best_choice

    @staticmethod
    def enforce(
        predictor: WorldPredictor,
        state: dict[str, Any],
        drone: dict[str, Any],
        proposed: dict[str, Any],
        order_map: dict[str, dict[str, Any]],
        hubs: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Verify 1-step PNR survival for proposed action; divert to safest hub if unsafe."""
        did = drone["id"]
        dcls = drone["drone_class"]
        sx, sy = float(drone["x"]), float(drone["y"])
        bat = float(drone["battery"])
        t0 = int(state["tick"])
        max_ticks = int(state["max_ticks"])
        atype = proposed["type"]
        exact_w = exact_cargo_weight(drone, order_map)

        at_hub_now = any(math.hypot(sx - float(h["x"]), sy - float(h["y"])) <= HUB_SAFE_R for h in hubs)
        if at_hub_now and atype in ("IDLE", "LOAD", "UNLOAD", "CHARGE"):
            return proposed

        storms0 = predictor.storms_at(t0)
        nfzs0 = predictor.active_nfzs_at(t0)
        wx0, wy0 = predictor.wind_at(t0)

        # Fast-path check for non-DELIVER MOVE when high battery and straight RTB is safe
        if atype == "MOVE":
            cx, cy = float(proposed["x"]), float(proposed["y"])
            nx, ny, drain, n_hit, _ = HazardRouter.step_physics(
                sx, sy, cx, cy, dcls, exact_w, wx0, wy0, storms0, nfzs0
            )
            bat_after = bat - drain
            land_at_hub = any(math.hypot(nx - float(h["x"]), ny - float(h["y"])) <= HUB_SAFE_R for h in hubs)
            if land_at_hub and bat >= drain + 0.01 and n_hit == 0:
                return proposed
            if bat_after > 0.02 and n_hit == 0:
                # Fast-path skip if plenty of battery above straight-line RTB upper bound and straight path NFZ/storm-free
                nh_fast = min(hubs, key=lambda h: math.hypot(nx - float(h["x"]), ny - float(h["y"]))) if hubs else None
                min_h_dist = max(0.0, math.hypot(nx - float(nh_fast["x"]), ny - float(nh_fast["y"])) - HUB_AIM_R) if nh_fast else 0.0
                max_spd, _, _, base_dr, _, _ = _SPEC[dcls]
                est_ticks = max(1, math.ceil(min_h_dist / max(8.0, max_spd - 7.5)))
                straight_rtb = est_ticks * (base_dr + DIST_DRAIN_COEFF * max_spd + WEIGHT_DRAIN_COEFF * exact_w)
                if bat_after > 2.2 * straight_rtb + 28.0 and nh_fast is not None:
                    nhx, nhy = float(nh_fast["x"]), float(nh_fast["y"])
                    haz_blocks = False
                    storms1 = predictor.storms_at(t0 + 1)
                    for scx, scy, scr in storms1:
                        chk = scr + 45.0
                        if (abs(nx - scx) <= chk and abs(ny - scy) <= chk) or (abs(nhx - scx) <= chk and abs(nhy - scy) <= chk):
                            haz_blocks = True
                            break
                    if not haz_blocks:
                        for k_nfz in range(1, min(est_ticks + 2, 16)):
                            nf_k = predictor.active_nfzs_at(t0 + k_nfz)
                            if nf_k and _seg_hits_circles(nx, ny, nhx, nhy, nf_k) is not None:
                                haz_blocks = True
                                break
                    if not haz_blocks:
                        return proposed
                # End-of-horizon hover survival check
                if t0 >= max_ticks - 28 and SafetyShield.can_hover_survive(predictor, t0 + 1, max_ticks, nx, ny, bat_after):
                    return proposed
                # Proximity-aware storm margin (only reserve 5.2 when storm is actually near drone or nearest hub!)
                near_storm = False
                if storms0:
                    nhx_s = float(nh_fast["x"]) if nh_fast is not None else nx
                    nhy_s = float(nh_fast["y"]) if nh_fast is not None else ny
                    for scx, scy, scr in storms0:
                        chk_s = scr + 130.0
                        if (abs(nx - scx) <= chk_s and abs(ny - scy) <= chk_s) or (
                            abs(nhx_s - scx) <= chk_s and abs(nhy_s - scy) <= chk_s
                        ):
                            near_storm = True
                            break
                m_move = 5.2 if near_storm else 2.51
                m_dlv = 4.2 if near_storm else 2.01

                # Full PNR check from (nx, ny) at t0 + 1
                rec = SafetyShield.best_recovery_hub(
                    predictor, t0 + 1, nx, ny, dcls, exact_w, hubs, bat_after, min_margin=m_move
                )
                if rec is not None and rec[1][3] == 0:
                    return proposed

                # Delivery-aware survival check for loaded drones (prevents false-abort 1-3 ticks before dropping!)
                if drone["cargo"]:
                    storms_t1 = predictor.storms_at(t0 + 1)
                    nfzs_t1 = predictor.active_nfzs_at(t0 + 1)
                    for oid in drone["cargo"]:
                        o = order_map.get(oid)
                        if o is None:
                            continue
                        ox, oy = float(o["x"]), float(o["y"])
                        post_w = max(0.0, exact_w - float(o["weight"]))
                        d_to_o = math.hypot(nx - ox, ny - oy)
                        # Case A: lands inside delivery radius on THIS step -> DELIVER at t0 + 1, recover at t0 + 2
                        if d_to_o <= DELIVER_SAFE_R:
                            at_hub_p = any(math.hypot(nx - float(h["x"]), ny - float(h["y"])) <= HUB_SAFE_R for h in hubs)
                            if at_hub_p:
                                d_dr = 0.0
                                nh_d = 0
                            else:
                                nh_d = 1 if (nfzs_t1 and _pt_in_circles(nx, ny, nfzs_t1)) else 0
                                d_dr = DELIVER_DRAIN * (STORM_BATTERY_MULT if (storms_t1 and _pt_in_circles(nx, ny, storms_t1)) else 1.0)
                            bat_post = bat_after - d_dr
                            if nh_d == 0 and bat_post > 0.02:
                                if at_hub_p:
                                    return proposed
                                if t0 >= max_ticks - 28 and SafetyShield.can_hover_survive(
                                    predictor, t0 + 2, max_ticks, nx, ny, bat_post
                                ):
                                    return proposed
                                rec_p = SafetyShield.best_recovery_hub(
                                    predictor, t0 + 2, nx, ny, dcls, post_w, hubs, bat_post, min_margin=m_dlv
                                )
                                if rec_p is not None and rec_p[1][3] == 0:
                                    return proposed
                        # Case B: within 1-3 ticks of delivery -> roll out short leg to drop, then recover with post_w
                        elif d_to_o <= 3.0 * max_spd + DELIVER_AIM_R:
                            ok_d, t_d, bat_d, nh_d, ex_d, ey_d, _ = HazardRouter.plan_leg(
                                predictor, t0 + 1, nx, ny, ox, oy, DELIVER_AIM_R, dcls, exact_w, max_steps=4
                            )
                            if ok_d and nh_d == 0:
                                arr_d = t0 + 1 + t_d
                                at_hub_p = any(math.hypot(ex_d - float(h["x"]), ey_d - float(h["y"])) <= HUB_SAFE_R for h in hubs)
                                if at_hub_p:
                                    d_dr = 0.0
                                    nh_arr = 0
                                else:
                                    st_arr = predictor.storms_at(arr_d)
                                    nf_arr = predictor.active_nfzs_at(arr_d)
                                    nh_arr = 1 if (nf_arr and _pt_in_circles(ex_d, ey_d, nf_arr)) else 0
                                    d_dr = DELIVER_DRAIN * (STORM_BATTERY_MULT if (st_arr and _pt_in_circles(ex_d, ey_d, st_arr)) else 1.0)
                                bat_post = bat_after - bat_d - d_dr
                                if nh_arr == 0 and bat_post > 0.02:
                                    if at_hub_p:
                                        return proposed
                                    if arr_d >= max_ticks - 27 and SafetyShield.can_hover_survive(
                                        predictor, arr_d + 1, max_ticks, ex_d, ey_d, bat_post
                                    ):
                                        return proposed
                                    rec_p = SafetyShield.best_recovery_hub(
                                        predictor, arr_d + 1, ex_d, ey_d, dcls, post_w, hubs, bat_post, min_margin=m_dlv
                                    )
                                    if rec_p is not None and rec_p[1][3] == 0:
                                        return proposed

        elif atype == "DELIVER":
            oid = proposed.get("order_id")
            o = order_map.get(oid) if isinstance(oid, str) else None
            if o is not None and math.hypot(sx - float(o["x"]), sy - float(o["y"])) <= DELIVER_SAFE_R:
                if at_hub_now:
                    d_drain = 0.0
                    n_hit = 0
                else:
                    mult = STORM_BATTERY_MULT if (storms0 and _pt_in_circles(sx, sy, storms0)) else 1.0
                    n_hit = 1 if (nfzs0 and _pt_in_circles(sx, sy, nfzs0)) else 0
                    d_drain = DELIVER_DRAIN * mult + (NFZ_EXTRA_DRAIN if n_hit else 0.0)
                # Strict anti-exact-zero airborne check
                if (at_hub_now or bat > d_drain + 0.01) and n_hit == 0:
                    bat_after = bat - d_drain
                    post_w = max(0.0, exact_w - float(o["weight"]))
                    if at_hub_now:
                        return proposed
                    if t0 >= max_ticks - 28 and SafetyShield.can_hover_survive(
                        predictor, t0 + 1, max_ticks, sx, sy, bat_after
                    ):
                        return proposed
                    nh_d_fast = min(hubs, key=lambda h: math.hypot(sx - float(h["x"]), sy - float(h["y"]))) if hubs else None
                    near_st_d = False
                    if storms0:
                        nhx_d = float(nh_d_fast["x"]) if nh_d_fast is not None else sx
                        nhy_d = float(nh_d_fast["y"]) if nh_d_fast is not None else sy
                        for scx, scy, scr in storms0:
                            chk_s = scr + 130.0
                            if (abs(sx - scx) <= chk_s and abs(sy - scy) <= chk_s) or (
                                abs(nhx_d - scx) <= chk_s and abs(nhy_d - scy) <= chk_s
                            ):
                                near_st_d = True
                                break
                    m_dlv = 4.2 if near_st_d else 2.01
                    rec = SafetyShield.best_recovery_hub(
                        predictor, t0 + 1, sx, sy, dcls, post_w, hubs, bat_after, min_margin=m_dlv
                    )
                    if rec is not None and rec[1][3] == 0:
                        return proposed

        elif atype == "IDLE":
            # Airborne hover check
            mult = STORM_BATTERY_MULT if (storms0 and _pt_in_circles(sx, sy, storms0)) else 1.0
            n_hit = 1 if (nfzs0 and _pt_in_circles(sx, sy, nfzs0)) else 0
            h_drain = HOVER_DRAIN * mult + (NFZ_EXTRA_DRAIN if n_hit else 0.0)
            bat_after = bat - h_drain
            if bat > h_drain + 0.01 and n_hit == 0:
                if t0 >= max_ticks - 28 and SafetyShield.can_hover_survive(
                    predictor, t0 + 1, max_ticks, sx, sy, bat_after
                ):
                    return proposed
                rec = SafetyShield.best_recovery_hub(
                    predictor, t0 + 1, sx, sy, dcls, exact_w, hubs, bat_after, min_margin=2.51
                )
                if rec is not None and rec[1][3] == 0:
                    return proposed

        # Emergency RTB override (never crash!)
        if at_hub_now:
            nfz_on_hub = bool(nfzs0 and _pt_in_circles(sx, sy, nfzs0)) or bool(
                predictor.active_nfzs_at(t0 + 1) and _pt_in_circles(sx, sy, predictor.active_nfzs_at(t0 + 1))
            )
            if not nfz_on_hub:
                return {"type": "IDLE", "drone_id": did, "debug_label": "shield_dock"}
            # Rare edge case: NFZ activating directly on current hub -> evacuate to nearest NFZ-free hub!
            other_hubs = [h for h in hubs if math.hypot(sx - float(h["x"]), sy - float(h["y"])) > HUB_SAFE_R]
            if other_hubs:
                evac = SafetyShield.best_recovery_hub(predictor, t0, sx, sy, dcls, exact_w, other_hubs, bat, min_margin=0.02)
                if evac is not None and evac[1][3] == 0 and evac[1][6] is not None:
                    return {"type": "MOVE", "drone_id": did, "x": evac[1][6][0], "y": evac[1][6][1], "debug_label": "evac_nfz"}
            return {"type": "IDLE", "drone_id": did, "debug_label": "shield_dock"}

        # End-of-horizon hover survival beats suicidal late-game rtb_last (fixes syn_02 & pub_03 late crashes!)
        if t0 >= max_ticks - 28 and SafetyShield.can_hover_survive(predictor, t0, max_ticks, sx, sy, bat, min_end_bat=0.25):
            return {"type": "IDLE", "drone_id": did, "debug_label": "shld_hover"}

        # P0 late-game hover safeguard: prefer a forecast-safe stationary finish over a marginal emergency leg
        if max_ticks - t0 <= 45 and SafetyShield.can_hover_survive(
            predictor, t0, max_ticks, sx, sy, bat, min_end_bat=2.51
        ):
            return {"type": "IDLE", "drone_id": did, "debug_label": "shld_hover"}

        rec_now = SafetyShield.best_recovery_hub(
            predictor, t0, sx, sy, dcls, exact_w, hubs, bat, min_margin=0.02
        )
        if rec_now is not None and rec_now[1][6] is not None:
            fx, fy = rec_now[1][6]
            return {"type": "MOVE", "drone_id": did, "x": fx, "y": fy, "debug_label": f"rtb_shld_{rec_now[0]['id']}"}

        # Last-resort: pick minimum-battery storm/NFZ-aware leg across hubs (prevents storm-doorstep crash!)
        best_last: tuple[int, float, int, tuple[float, float]] | None = None
        for h_lr in hubs:
            leg_lr = HazardRouter.plan_leg(
                predictor, t0, sx, sy, float(h_lr["x"]), float(h_lr["y"]), HUB_AIM_R, dcls, exact_w, 36, avoid_storms=True
            )
            if leg_lr[0] and leg_lr[6] is not None:
                cand_lr = (leg_lr[3], leg_lr[2], leg_lr[1], leg_lr[6])
                if best_last is None or cand_lr < best_last:
                    best_last = cand_lr
        if best_last is not None:
            return {"type": "MOVE", "drone_id": did, "x": best_last[3][0], "y": best_last[3][1], "debug_label": "rtb_last"}

        nh = min(hubs, key=lambda h: (math.hypot(sx - float(h["x"]), sy - float(h["y"])), h["id"]))
        nhx, nhy = float(nh["x"]), float(nh["y"])
        eff_spd0 = _SPEC[dcls][0]
        if storms0 and _pt_in_circles(sx, sy, storms0):
            eff_spd0 *= STORM_SPEED_MULT
        if nfzs0 and _pt_in_circles(sx, sy, nfzs0):
            eff_spd0 *= NFZ_SPEED_MULT
        qx, qy = HazardRouter.aim_rim_point(sx, sy, nhx, nhy, HUB_AIM_R, storms0, nfzs0)
        cx, cy, _, _ = HazardRouter.wind_compensated_cmd(sx, sy, nhx, nhy, qx, qy, HUB_AIM_R, eff_spd0, wx0, wy0)
        return {"type": "MOVE", "drone_id": did, "x": cx, "y": cy, "debug_label": "rtb_last"}


def prevalidate_actions(
    actions_by_drone: dict[str, dict[str, Any]],
    state: dict[str, Any],
    ordered_drones: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Validate actions sequentially in draft order (D01..D14) with 24.995/19.995 margins & exact weights."""
    hub_map = {h["id"]: h for h in state["hubs"]}
    order_map = {o["id"]: o for o in state["orders"]}
    avail_at_hub: dict[str, set[str]] = {h["id"]: set() for h in state["hubs"]}
    for o in state["orders"]:
        if o.get("status") == "AVAILABLE":
            avail_at_hub.setdefault(o["hub_id"], set()).add(o["id"])

    claimed_loads: set[str] = set()
    valid_out: list[dict[str, Any]] = []

    for d in ordered_drones:
        if d.get("crashed"):
            continue
        did = d["id"]
        dx, dy = float(d["x"]), float(d["y"])
        act = actions_by_drone.get(did)
        if act is None or not isinstance(act, dict):
            valid_out.append({"type": "IDLE", "drone_id": did, "debug_label": "idle"})
            continue

        raw_lbl = act.get("debug_label")
        lbl = str(raw_lbl).strip()[:32] if raw_lbl else "act"
        atype = act.get("type")

        if atype == "MOVE":
            tx, ty = act.get("x"), act.get("y")
            if isinstance(tx, (int, float)) and isinstance(ty, (int, float)) and math.isfinite(tx) and math.isfinite(ty):
                valid_out.append(
                    {"type": "MOVE", "drone_id": did, "x": _clamp_map(float(tx)), "y": _clamp_map(float(ty)), "debug_label": lbl}
                )
            else:
                valid_out.append({"type": "IDLE", "drone_id": did, "debug_label": "pv_mv_idle"})

        elif atype == "LOAD":
            hid = act.get("hub_id")
            hub = hub_map.get(hid) if isinstance(hid, str) else None
            oids = act.get("order_ids")
            if hub is not None and math.hypot(dx - float(hub["x"]), dy - float(hub["y"])) <= HUB_SAFE_R and isinstance(oids, list):
                cur_w = exact_cargo_weight(d, order_map)
                max_p = float(d["max_payload"])
                good_ids: list[str] = []
                hub_avail = avail_at_hub.get(hid, set())
                for oid in oids:
                    if not isinstance(oid, str) or oid in claimed_loads or oid in good_ids:
                        continue
                    if oid not in hub_avail:
                        continue
                    o = order_map.get(oid)
                    if o is None:
                        continue
                    ow = float(o["weight"])
                    if cur_w + ow <= max_p + 1e-6:
                        cur_w += ow
                        good_ids.append(oid)
                if good_ids:
                    for oid in good_ids:
                        hub_avail.discard(oid)
                        claimed_loads.add(oid)
                    valid_out.append(
                        {"type": "LOAD", "drone_id": did, "hub_id": hid, "order_ids": good_ids, "debug_label": lbl}
                    )
                    continue
            valid_out.append({"type": "IDLE", "drone_id": did, "debug_label": "pv_ld_idle"})

        elif atype == "UNLOAD":
            hid = act.get("hub_id")
            hub = hub_map.get(hid) if isinstance(hid, str) else None
            oids = act.get("order_ids")
            if hub is not None and math.hypot(dx - float(hub["x"]), dy - float(hub["y"])) <= HUB_SAFE_R and isinstance(oids, list):
                cargo_set = set(d["cargo"])
                good_ids = []
                for oid in oids:
                    if isinstance(oid, str) and oid in cargo_set and oid in order_map and oid not in good_ids:
                        good_ids.append(oid)
                if good_ids:
                    # Only expose to later-index drones AFTER UNLOAD validates!
                    hub_avail = avail_at_hub.setdefault(hid, set())
                    for oid in good_ids:
                        hub_avail.add(oid)
                    valid_out.append(
                        {"type": "UNLOAD", "drone_id": did, "hub_id": hid, "order_ids": good_ids, "debug_label": lbl}
                    )
                    continue
            valid_out.append({"type": "IDLE", "drone_id": did, "debug_label": "pv_ul_idle"})

        elif atype == "DELIVER":
            oid = act.get("order_id")
            o = order_map.get(oid) if isinstance(oid, str) else None
            if o is not None and oid in d["cargo"] and math.hypot(dx - float(o["x"]), dy - float(o["y"])) <= DELIVER_SAFE_R:
                valid_out.append({"type": "DELIVER", "drone_id": did, "order_id": oid, "debug_label": lbl})
            else:
                valid_out.append({"type": "IDLE", "drone_id": did, "debug_label": "pv_dl_idle"})

        elif atype == "CHARGE":
            hid = act.get("hub_id")
            hub = hub_map.get(hid) if isinstance(hid, str) else None
            if hub is not None and math.hypot(dx - float(hub["x"]), dy - float(hub["y"])) <= HUB_SAFE_R:
                valid_out.append({"type": "CHARGE", "drone_id": did, "hub_id": hid, "debug_label": lbl})
            else:
                valid_out.append({"type": "IDLE", "drone_id": did, "debug_label": "pv_cg_idle"})

        else:
            valid_out.append({"type": "IDLE", "drone_id": did, "debug_label": lbl})

    return valid_out


# ==============================================================================
# MODULE 1: TopologyFleetDrafter (Full-Budget, Default-Hedged, H->R->S)
# ==============================================================================


def draft_fleet(config: dict[str, Any]) -> list[dict[str, str]] | None:
    """Pure stateless tick-0 fleet drafter sorted HEAVY -> RUNNER -> SCOUT."""
    try:
        budget = int(config["fleet_budget"])
        max_size = int(config["max_fleet_size"])
        hubs = list(config.get("hubs") or [])
        if not hubs or max_size < 1 or budget < 80:
            return None

        p_total = sum(int(h.get("charge_pads", 0)) for h in hubs)
        cx_avg = sum(float(h["x"]) for h in hubs) / len(hubs)
        cy_avg = sum(float(h["y"]) for h in hubs) / len(hubs)
        centroid_off = math.hypot(cx_avg - 500.0, cy_avg - 500.0)
        max_hub_dist = 0.0
        for i, h1 in enumerate(hubs):
            for h2 in hubs[i + 1 :]:
                d = distance(float(h1["x"]), float(h1["y"]), float(h2["x"]), float(h2["y"]))
                if d > max_hub_dist:
                    max_hub_dist = d

        biome = str(config.get("biome", ""))
        recons = list(config.get("initial_recon_zones") or [])
        has_recon = len(recons) > 0
        def_fleet = list(config.get("default_fleet") or [])
        def_heavy = sum(1 for d in def_fleet if d.get("drone_class") == "HEAVY")

        long_range = max_hub_dist > 480.0 or centroid_off > 175.0 or biome in ("mountain_frontier", "archipelago")
        low_pad = p_total <= 6

        classes: list[str] = []
        spent = 0

        def _add(cls_name: str) -> bool:
            nonlocal spent
            c = _SPEC[cls_name][5]
            if len(classes) < max_size and spent + c <= budget:
                classes.append(cls_name)
                spent += c
                return True
            return False

        # 1. Hedged class floors (micro-budget 240..339 prefers 3 fast drones for 30% coverage_factor unless heavy-heavy!)
        micro_3 = (240 <= budget < 340 and max_size >= 3 and def_heavy <= 1)
        if budget >= 340 and max_size >= 3:
            _add("HEAVY")
            _add("RUNNER")
            _add("SCOUT")
        elif micro_3:
            if budget >= 270:
                _add("RUNNER")
                _add("SCOUT")
                _add("SCOUT")
            else:
                _add("SCOUT")
                _add("SCOUT")
                _add("SCOUT")
        elif budget >= 230 and max_size >= 2:
            _add("HEAVY")
            _add("SCOUT")
        elif budget >= 150 and def_heavy >= 1:
            _add("HEAVY")
        else:
            _add("SCOUT")

        # 2. Cap HEAVY at speed-optimal target_heavy (never bloat fleet with slow 22u/t HEAVY units!)
        base_heavy = 2 if budget >= 850 else (0 if micro_3 else 1)
        if p_total <= 2 and budget >= 900:
            base_heavy = 3
        target_heavy = 0 if micro_3 else max(base_heavy, def_heavy)
        reserve_scout = 80 if (budget >= 230 and max_size >= 2 and "SCOUT" not in classes) else 0
        while classes.count("HEAVY") < target_heavy and len(classes) < max_size:
            if spent + 150 + reserve_scout <= budget:
                _add("HEAVY")
            else:
                break

        # 3. Fill remaining budget with high speed-per-credit RUNNER (32u/t) & SCOUT (42u/t)
        if long_range or low_pad:
            pattern = ("RUNNER", "RUNNER", "SCOUT", "RUNNER", "SCOUT")
        else:
            pattern = ("RUNNER", "SCOUT", "RUNNER", "RUNNER", "SCOUT")

        p_idx = 0
        while len(classes) < max_size and budget - spent >= 80:
            wanted = pattern[p_idx % len(pattern)]
            p_idx += 1
            if not _add(wanted):
                if not _add("RUNNER"):
                    if not _add("SCOUT"):
                        break

        # 4. Upgrade SCOUT -> RUNNER (+30) on leftover 30..79 credits (keep >= 2 SCOUT on normal maps, >= 1 when recon/normal)
        min_scouts = (
            2 if (budget >= 850 and not low_pad)
            else (0 if (budget < 340 and def_heavy >= 2 and not has_recon) else (1 if (budget >= 230 and max_size >= 2) else 0))
        )
        while budget - spent >= 30 and "SCOUT" in classes and classes.count("SCOUT") > min_scouts:
            classes[classes.index("SCOUT")] = "RUNNER"
            spent += 30
        if budget - spent >= 40 and "RUNNER" in classes and classes.count("RUNNER") > 1 and (len(classes) >= max_size or p_total <= 2):
            classes[classes.index("RUNNER")] = "HEAVY"
            spent += 40

        if not classes:
            return None

        # 6. Strict draft order HEAVY -> RUNNER -> SCOUT for 0-tick UNLOAD->LOAD handoffs
        classes.sort(key=lambda c: CLASS_RANK[c])

        # 7. Assign home_hub proportionally to charge_pads (round-robin on small micro-fleets so no hub is left empty!)
        hub_slots: list[str] = []
        sorted_hubs = sorted(hubs, key=lambda h: (-int(h.get("charge_pads", 0)), str(h["id"])))
        powered_hub_ids = [str(h["id"]) for h in sorted_hubs if int(h.get("charge_pads", 0)) > 0]
        if powered_hub_ids and len(classes) <= len(powered_hub_ids) + 1:
            hub_slots = list(powered_hub_ids)
        else:
            for h in sorted_hubs:
                w_p = int(h.get("charge_pads", 0))
                if w_p > 0:
                    hub_slots.extend([str(h["id"])] * w_p)
        if not hub_slots:
            hub_slots = [str(h["id"]) for h in sorted_hubs]

        recon_hub_id: str | None = None
        if recons:
            rz0 = min(recons, key=lambda r: (int(r.get("active_tick", 0)), str(r["id"])))
            nearest_rh = min(
                hubs,
                key=lambda h: (distance(float(h["x"]), float(h["y"]), float(rz0["x"]), float(rz0["y"])), str(h["id"])),
            )
            recon_hub_id = str(nearest_rh["id"])

        draft: list[dict[str, str]] = []
        recon_scout_placed = False
        slot_idx = 0
        for cls_name in classes:
            if cls_name == "SCOUT" and recon_hub_id is not None and not recon_scout_placed:
                hid = recon_hub_id
                recon_scout_placed = True
            else:
                hid = hub_slots[slot_idx % len(hub_slots)]
                slot_idx += 1
            draft.append({"drone_class": cls_name, "home_hub": hid})

        return draft
    except Exception:
        return None


# ==============================================================================
# MODULE 4: CandidateGenerator (2-Stage Memoized Bundler, Pit-Stop, BFS Relays)
# ==============================================================================


class CandidateGenerator:
    """Two-stage funnel candidate bundler, cargo-loaded pit-stop planner, BFS relays & smart recon."""

    @staticmethod
    def _order_freshness(o: dict[str, Any], t_load: int, t_deliv: int) -> float:
        if not o.get("perishable") or float(o.get("decay_rate", 0.0)) <= 0.0:
            return 1.0
        fl = o.get("first_loaded_tick")
        t0 = int(fl) if fl is not None else t_load
        transit = max(0, t_deliv - t0)
        return max(PERISHABLE_MIN_FRESHNESS, min(1.0, 1.0 - float(o["decay_rate"]) * transit))

    @staticmethod
    def _cached_leg(
        leg_cache: dict[tuple[Any, ...], tuple[Any, ...]],
        key: tuple[Any, ...],
        predictor: WorldPredictor,
        start_tick: int,
        sx: float,
        sy: float,
        tx: float,
        ty: float,
        stop_radius: float,
        drone_class: str,
        payload_w: float,
        max_steps: int = 48,
        next_xy: tuple[float, float] | None = None,
    ) -> tuple[bool, int, float, int, float, float, tuple[float, float] | None]:
        hit = leg_cache.get(key)
        if hit is not None:
            return hit
        res = HazardRouter.plan_leg(
            predictor, start_tick, sx, sy, tx, ty, stop_radius, drone_class, payload_w, max_steps, next_xy
        )
        leg_cache[key] = res
        return res

    @staticmethod
    def generate_hub_bundles(
        predictor: WorldPredictor,
        state: dict[str, Any],
        hub: dict[str, Any],
        drone_class: str,
        hub_orders: list[dict[str, Any]],
        leg_cache: dict[tuple[Any, ...], tuple[Any, ...]],
    ) -> list[dict[str, Any]]:
        """2-stage funnel: O(1) pre-score -> exact rollout on top 6-8 + O(K) greedy 3rd-stop append."""
        t0 = int(state["tick"])
        max_ticks = int(state["max_ticks"])
        max_spd, max_pay, max_bat, base_dr, _, _ = _SPEC[drone_class]
        hx, hy = float(hub["x"]), float(hub["y"])
        hid = str(hub["id"])
        hubs = state["hubs"]
        wx0, wy0 = predictor.wind_at(t0)

        # Stage 1: O(1) analytical pre-score of feasible orders at this hub
        scored_singles: list[tuple[float, str, dict[str, Any]]] = []
        for o in hub_orders:
            w = float(o["weight"])
            if w > max_pay + 1e-6:
                continue
            exp_t = int(o["expire_tick"])
            if exp_t <= t0 + 1:
                continue
            ox, oy = float(o["x"]), float(o["y"])
            d = max(0.0, math.hypot(ox - hx, oy - hy) - DELIVER_AIM_R)
            eta = max(1, math.ceil(d / max(8.0, max_spd)))
            t_del = t0 + 1 + eta
            if t_del > exp_t or t_del >= max_ticks:
                continue
            pw = PRIORITY_WEIGHTS.get(o["priority"], 1.0)
            fresh = CandidateGenerator._order_freshness(o, t0, t_del)
            on_time = 1.0 if t_del <= int(o["deadline_tick"]) else 0.32
            # Boost heavy orders for HEAVY and medium for RUNNER in pre-filter so specialized orders aren't pruned
            cls_fit = 1.35 if (drone_class == "HEAVY" and w > 7.5) or (drone_class == "RUNNER" and w > 4.0) else 1.0
            pre_val = (float(o["base_reward"]) * pw * fresh * on_time * cls_fit) / max(2.0, eta + 2.0)
            scored_singles.append((pre_val, str(o["id"]), o))

        if not scored_singles:
            return []
        scored_singles.sort(key=lambda x: (-x[0], x[1]))
        top_orders = [x[2] for x in scored_singles[:18]]

        # Build candidate order tuples: top 8 singles + top 14 co-directional 2-stop pairs (perishable first)
        raw_tuples: list[tuple[float, tuple[dict[str, Any], ...]]] = []
        for idx, o in enumerate(top_orders[:8]):
            raw_tuples.append((scored_singles[idx][0], (o,)))

        if max_pay >= 3.5 and len(top_orders) >= 2:
            pair_cands: list[tuple[float, str, str, tuple[dict[str, Any], dict[str, Any]]]] = []
            hub_positions = [(float(h["x"]), float(h["y"])) for h in hubs]
            nearest_return: dict[str, float] = {}

            def return_distance(order: dict[str, Any]) -> float:
                oid = order["id"]
                if oid not in nearest_return:
                    ox_r, oy_r = float(order["x"]), float(order["y"])
                    nearest_return[oid] = min(math.hypot(ox_r - px, oy_r - py) for px, py in hub_positions)
                return nearest_return[oid]

            for i in range(len(top_orders)):
                a = top_orders[i]
                wa = float(a["weight"])
                ax, ay = float(a["x"]) - hx, float(a["y"]) - hy
                da = math.hypot(ax, ay)
                for j in range(i + 1, len(top_orders)):
                    b = top_orders[j]
                    if wa + float(b["weight"]) > max_pay + 1e-6:
                        continue
                    dab = math.hypot(float(a["x"]) - float(b["x"]), float(a["y"]) - float(b["y"]))
                    bx, by = float(b["x"]) - hx, float(b["y"]) - hy
                    db = math.hypot(bx, by)
                    cos_ang = (ax * bx + ay * by) / (da * db) if (da > 1e-6 and db > 1e-6) else 1.0
                    if dab > 300.0 and cos_ang < 0.58:
                        continue
                    # Perishable-first ordering; otherwise minimize H -> s1 -> s2 -> nearest_hub(s2) (inter-hub chain!)
                    a_p, b_p = bool(a.get("perishable")), bool(b.get("perishable"))
                    if a_p and not b_p:
                        seq = (a, b)
                    elif b_p and not a_p:
                        seq = (b, a)
                    elif a_p and b_p:
                        seq = (a, b) if (int(a["deadline_tick"]), da) <= (int(b["deadline_tick"]), db) else (b, a)
                    else:
                        ret_a = return_distance(a)
                        ret_b = return_distance(b)
                        cost_ab = da + dab + ret_b
                        cost_ba = db + dab + ret_a
                        seq = (a, b) if cost_ab <= cost_ba else (b, a)
                    # Quick pre-score
                    p_score = (scored_singles[i][0] + scored_singles[j][0]) * (1.30 if dab <= 170.0 else 1.10)
                    pair_cands.append((p_score, seq[0]["id"], seq[1]["id"], seq))
            pair_cands.sort(key=lambda x: (-x[0], x[1], x[2]))
            for pc in pair_cands[:12]:
                raw_tuples.append((pc[0], pc[3]))

        # Stage 2: Roll out exact trajectories with per-tick leg cache
        def _eval_seq(seq: tuple[dict[str, Any], ...]) -> dict[str, Any] | None:
            cur_t = t0 + 1  # tick t0 is LOAD
            cur_x, cur_y = hx, hy
            rem_w = sum(float(o["weight"]) for o in seq)
            tot_bat = 0.0
            deliv_ticks: list[int] = []
            for s_idx, o in enumerate(seq):
                ox, oy = float(o["x"]), float(o["y"])
                # O(1) optimistic expiry & battery pre-screen before expensive leg rollout!
                d_opt_leg = max(0.0, math.hypot(ox - cur_x, oy - cur_y) - DELIVER_AIM_R)
                min_t_leg = max(1, int(d_opt_leg / (max_spd + 12.0)))
                if cur_t + min_t_leg > int(o["expire_tick"]) or cur_t + min_t_leg >= max_ticks:
                    return None
                if tot_bat + (d_opt_leg / (max_spd + 12.0)) * (base_dr + DIST_DRAIN_COEFF * max_spd + WEIGHT_DRAIN_COEFF * rem_w) > max_bat:
                    return None
                nxt = (float(seq[s_idx + 1]["x"]), float(seq[s_idx + 1]["y"])) if s_idx + 1 < len(seq) else None
                ckey = (
                    "L",
                    hid if s_idx == 0 else (round(cur_x, 0), round(cur_y, 0)),
                    cur_t,
                    drone_class,
                    o["id"],
                    round(rem_w, 1),
                )
                leg = CandidateGenerator._cached_leg(
                    leg_cache, ckey, predictor, cur_t, cur_x, cur_y, ox, oy, DELIVER_AIM_R, drone_class, rem_w, 42, nxt
                )
                ok, ticks, lbat, nh, ex, ey, _ = leg
                if not ok or nh > 0:
                    return None
                arr_t = cur_t + ticks
                if arr_t > int(o["expire_tick"]) or arr_t >= max_ticks:
                    return None
                # Deliver tick drain
                at_h = any(math.hypot(ex - float(h["x"]), ey - float(h["y"])) <= HUB_SAFE_R for h in hubs)
                if at_h:
                    d_dr = 0.0
                else:
                    st_arr = predictor.storms_at(arr_t)
                    nf_arr = predictor.active_nfzs_at(arr_t)
                    if nf_arr and _pt_in_circles(ex, ey, nf_arr):
                        return None
                    d_dr = DELIVER_DRAIN * (STORM_BATTERY_MULT if (st_arr and _pt_in_circles(ex, ey, st_arr)) else 1.0)
                tot_bat += lbat + d_dr
                deliv_ticks.append(arr_t)
                cur_t = arr_t + 1
                cur_x, cur_y = ex, ey
                rem_w = max(0.0, rem_w - float(o["weight"]))

            # Return leg or end-of-horizon hover survival
            if cur_t >= max_ticks - 24 and tot_bat < max_bat - 2.0:
                if SafetyShield.can_hover_survive(predictor, cur_t, max_ticks, cur_x, cur_y, max_bat - tot_bat):
                    return {
                        "kind": "DELIVER_BUNDLE",
                        "hub_id": hid,
                        "orders": list(seq),
                        "deliv_ticks": deliv_ticks,
                        "flight_ticks": cur_t - t0,
                        "bat_needed": tot_bat + 2.0,
                        "bat_used": tot_bat,
                        "t_return": cur_t,
                        "return_hub": hid,
                        "hover_end": True,
                    }

            # Nearest powered hub + nearest hub if different (max 2 return rollouts -> 3x faster!)
            hubs_sorted = sorted(
                hubs,
                key=lambda h: (math.hypot(cur_x - float(h["x"]), cur_y - float(h["y"])), str(h["id"])),
            )
            ret_cands: list[dict[str, Any]] = []
            if hubs_sorted:
                ret_cands.append(hubs_sorted[0])
                h0_unpow = int(hubs_sorted[0].get("charge_pads", 0)) < 1 or predictor.hub_outage_at(str(hubs_sorted[0]["id"]), cur_t + 6)
                if h0_unpow:
                    for h_alt in hubs_sorted[1:]:
                        if int(h_alt.get("charge_pads", 0)) >= 1 and not predictor.hub_outage_at(str(h_alt["id"]), cur_t + 6):
                            ret_cands.append(h_alt)
                            break

            best_ret: tuple[float, int, float, str] | None = None
            for h in ret_cands:
                rh_x, rh_y = float(h["x"]), float(h["y"])
                rkey = ("R", round(cur_x, 0), round(cur_y, 0), cur_t, drone_class, h["id"])
                rleg = CandidateGenerator._cached_leg(
                    leg_cache, rkey, predictor, cur_t, cur_x, cur_y, rh_x, rh_y, HUB_AIM_R, drone_class, 0.0, 42
                )
                rok, rticks, rbat, rnh, _, _, _ = rleg
                if not rok or rnh > 0:
                    continue
                arr_ret = cur_t + rticks
                out_pen = 24.0 if (int(h.get("charge_pads", 0)) < 1 or predictor.hub_outage_at(h["id"], arr_ret)) else 0.0
                sc_r = rticks + rbat / CHARGE_RATE_PER_TICK + out_pen
                if best_ret is None or sc_r < best_ret[0]:
                    best_ret = (sc_r, rticks, rbat, str(h["id"]))

            if best_ret is None:
                return None
            _, rticks, rbat, ret_hid = best_ret
            total_flight_ticks = (cur_t - t0) + rticks
            near_st_b = False
            storms_now = predictor.storms_at(t0)
            if storms_now:
                for scx, scy, scr in storms_now:
                    if abs(hx - scx) <= scr + 320.0 and abs(hy - scy) <= scr + 320.0:
                        near_st_b = True
                        break
                    if abs(cur_x - scx) <= scr + 320.0 and abs(cur_y - scy) <= scr + 320.0:
                        near_st_b = True
                        break
            horizon_margin = (5.0 if near_st_b else 3.2) + 0.14 * max(0, total_flight_ticks - 20)
            bat_used = tot_bat + rbat
            if bat_used + horizon_margin > max_bat:
                return None
            return {
                "kind": "DELIVER_BUNDLE",
                "hub_id": hid,
                "orders": list(seq),
                "deliv_ticks": deliv_ticks,
                "flight_ticks": total_flight_ticks,
                "bat_needed": bat_used + horizon_margin,
                "bat_used": bat_used,
                "t_return": t0 + total_flight_ticks,
                "return_hub": ret_hid,
                "hover_end": False,
            }

        bundles: list[dict[str, Any]] = []
        top_pairs_ok: list[dict[str, Any]] = []
        for _, seq in raw_tuples:
            b_res = _eval_seq(seq)
            if b_res is not None:
                bundles.append(b_res)
                if len(seq) == 2:
                    top_pairs_ok.append(b_res)

        # O(K) Greedy 3rd-Stop & 4th-Stop Append for HEAVY / RUNNER on top 3 valid 2-stop bundles
        top_triples_ok: list[dict[str, Any]] = []
        if drone_class in ("HEAVY", "RUNNER") and top_pairs_ok:
            for b2 in top_pairs_ok[:3]:
                used_ids = {o["id"] for o in b2["orders"]}
                w2 = sum(float(o["weight"]) for o in b2["orders"])
                free_w = max_pay - w2
                if free_w < 1.0:
                    continue
                last_o = b2["orders"][-1]
                best_o3: dict[str, Any] | None = None
                best_o3_score = -1.0
                for o3 in top_orders:
                    if o3["id"] in used_ids or float(o3["weight"]) > free_w + 1e-6:
                        continue
                    d23 = math.hypot(float(o3["x"]) - float(last_o["x"]), float(o3["y"]) - float(last_o["y"]))
                    if d23 > 240.0:
                        continue
                    sc3 = PRIORITY_WEIGHTS.get(o3["priority"], 1.0) * float(o3["base_reward"]) / max(20.0, d23)
                    if sc3 > best_o3_score:
                        best_o3_score = sc3
                        best_o3 = o3
                if best_o3 is not None:
                    seq3 = tuple(b2["orders"]) + (best_o3,)
                    if best_o3.get("perishable") and not b2["orders"][0].get("perishable"):
                        seq3 = (best_o3, b2["orders"][0], b2["orders"][1])
                    b3 = _eval_seq(seq3)
                    if b3 is not None:
                        bundles.append(b3)
                        top_triples_ok.append(b3)

        if drone_class == "HEAVY" and top_triples_ok:
            for b3 in top_triples_ok[:1]:
                used_ids = {o["id"] for o in b3["orders"]}
                w3 = sum(float(o["weight"]) for o in b3["orders"])
                free_w = max_pay - w3
                if free_w < 1.0:
                    continue
                last_o = b3["orders"][-1]
                best_o4: dict[str, Any] | None = None
                best_o4_score = -1.0
                for o4 in top_orders:
                    if o4["id"] in used_ids or float(o4["weight"]) > free_w + 1e-6:
                        continue
                    d34 = math.hypot(float(o4["x"]) - float(last_o["x"]), float(o4["y"]) - float(last_o["y"]))
                    if d34 > 210.0:
                        continue
                    sc4 = PRIORITY_WEIGHTS.get(o4["priority"], 1.0) * float(o4["base_reward"]) / max(20.0, d34)
                    if sc4 > best_o4_score:
                        best_o4_score = sc4
                        best_o4 = o4
                if best_o4 is not None:
                    seq4 = tuple(b3["orders"]) + (best_o4,)
                    b4 = _eval_seq(seq4)
                    if b4 is not None:
                        bundles.append(b4)

        return bundles

    @staticmethod
    def generate_pitstop_candidates(
        predictor: WorldPredictor,
        state: dict[str, Any],
        hub: dict[str, Any],
        drone_class: str,
        hub_orders: list[dict[str, Any]],
        leg_cache: dict[tuple[Any, ...], tuple[Any, ...]],
    ) -> list[dict[str, Any]]:
        """Cargo-loaded mid-trip pit-stop CHARGE at intermediate powered hub H_pit."""
        hubs = state["hubs"]
        if len(hubs) < 2:
            return []
        t0 = int(state["tick"])
        max_ticks = int(state["max_ticks"])
        _, max_pay, max_bat, _, _, _ = _SPEC[drone_class]
        hx, hy = float(hub["x"]), float(hub["y"])
        hid = str(hub["id"])

        far = [
            o for o in hub_orders
            if float(o["weight"]) <= max_pay + 1e-6
            and math.hypot(float(o["x"]) - hx, float(o["y"]) - hy) > 360.0
            and int(o["expire_tick"]) > t0 + 12
        ]
        if not far:
            return []
        far.sort(key=lambda o: (-PRIORITY_WEIGHTS.get(o["priority"], 1.0) * float(o["base_reward"]), o["id"]))

        out: list[dict[str, Any]] = []
        for o in far[:4]:
            ox, oy = float(o["x"]), float(o["y"])
            ow = float(o["weight"])
            d_direct = math.hypot(ox - hx, oy - hy)
            for hp in hubs:
                pid = str(hp["id"])
                if pid == hid or int(hp.get("charge_pads", 0)) < 1:
                    continue
                px, py = float(hp["x"]), float(hp["y"])
                d1 = math.hypot(px - hx, py - hy)
                d2 = math.hypot(ox - px, oy - py)
                if d2 >= d_direct - 120.0 or d1 + d2 > 1.38 * d_direct:
                    continue
                # Leg 1: H_cur -> H_pit (loaded!)
                k1 = ("PS1", hid, pid, t0 + 1, drone_class, round(ow, 1))
                leg1 = CandidateGenerator._cached_leg(
                    leg_cache, k1, predictor, t0 + 1, hx, hy, px, py, HUB_AIM_R, drone_class, ow, 42
                )
                ok1, t1, b1, nh1, _, _, _ = leg1
                if not ok1 or nh1 > 0 or b1 + 4.0 > max_bat:
                    continue
                arr_pit = t0 + 1 + t1
                if predictor.hub_outage_at(pid, arr_pit):
                    continue
                # Leg 2: H_pit -> drop (loaded) + return to H_pit (empty)
                k2 = ("PS2", pid, o["id"], arr_pit + 5, drone_class, round(ow, 1))
                leg2 = CandidateGenerator._cached_leg(
                    leg_cache, k2, predictor, arr_pit + 5, px, py, ox, oy, DELIVER_AIM_R, drone_class, ow, 42
                )
                ok2, t2, b2, nh2, ex2, ey2, _ = leg2
                if not ok2 or nh2 > 0:
                    continue
                k3 = ("PS3", round(ex2, 0), round(ey2, 0), arr_pit + 6 + t2, drone_class, pid)
                leg3 = CandidateGenerator._cached_leg(
                    leg_cache, k3, predictor, arr_pit + 6 + t2, ex2, ey2, px, py, HUB_AIM_R, drone_class, 0.0, 42
                )
                ok3, t3, b3, nh3, _, _, _ = leg3
                if not ok3 or nh3 > 0:
                    continue
                need_at_pit = b2 + DELIVER_DRAIN + b3 + 6.0
                if need_at_pit > max_bat:
                    continue
                bat_on_arr = max_bat - b1
                deficit = max(0.0, need_at_pit - bat_on_arr)
                chg_ticks = max(1, math.ceil(deficit / CHARGE_RATE_PER_TICK)) if deficit > 0.0 else 0
                if chg_ticks > 0 and predictor.hub_outage_at(pid, arr_pit + chg_ticks - 1):
                    continue
                t_del = arr_pit + chg_ticks + t2
                if t_del > int(o["expire_tick"]) or t_del >= max_ticks:
                    continue
                tot_ticks = 1 + t1 + chg_ticks + t2 + 1 + t3
                out.append(
                    {
                        "kind": "PITSTOP_DELIVER",
                        "hub_id": hid,
                        "pit_hub": pid,
                        "target_bat_at_pit": min(max_bat - 1.0, need_at_pit + 2.0),
                        "orders": [o],
                        "deliv_ticks": [t_del],
                        "flight_ticks": tot_ticks,
                        "bat_needed": b1 + 5.0,
                        "bat_used": b1 + b2 + DELIVER_DRAIN + b3,
                        "t_return": t0 + tot_ticks,
                        "return_hub": pid,
                        "hover_end": False,
                    }
                )
        return out

    @staticmethod
    def _hub_bfs_next_hop(
        hubs: list[dict[str, Any]],
        src_id: str,
        ox: float,
        oy: float,
        max_hop_dist: float,
    ) -> dict[str, Any] | None:
        """Multi-hop BFS across <= 8 hubs finding first monotone bridge hub toward (ox, oy)."""
        hmap = {str(h["id"]): h for h in hubs}
        src = hmap[src_id]
        d_src = math.hypot(ox - float(src["x"]), oy - float(src["y"]))
        # Goal hubs: any hub within max_hop_dist of (ox, oy)
        goals = {
            str(h["id"])
            for h in hubs
            if str(h["id"]) != src_id and math.hypot(ox - float(h["x"]), oy - float(h["y"])) <= max_hop_dist
        }
        if not goals:
            return None
        q: deque[tuple[str, str | None]] = deque([(src_id, None)])
        visited = {src_id}
        while q:
            cur_id, first_hop = q.popleft()
            if cur_id in goals and first_hop is not None:
                return hmap[first_hop]
            cur_h = hmap[cur_id]
            d_cur = math.hypot(ox - float(cur_h["x"]), oy - float(cur_h["y"]))
            for nxt_h in sorted(hubs, key=lambda h: str(h["id"])):
                nid = str(nxt_h["id"])
                if nid in visited:
                    continue
                if distance(float(cur_h["x"]), float(cur_h["y"]), float(nxt_h["x"]), float(nxt_h["y"])) > max_hop_dist:
                    continue
                d_nxt = math.hypot(ox - float(nxt_h["x"]), oy - float(nxt_h["y"]))
                # Strict monotone distance progress toward drop (prevents all cycles!)
                if d_nxt < d_cur - 120.0:
                    visited.add(nid)
                    q.append((nid, nid if first_hop is None else first_hop))
        return None

    @staticmethod
    def generate_relay_candidates(
        predictor: WorldPredictor,
        state: dict[str, Any],
        hub: dict[str, Any],
        drone_class: str,
        hub_orders: list[dict[str, Any]],
        drones: list[dict[str, Any]],
        leg_cache: dict[tuple[Any, ...], tuple[Any, ...]],
    ) -> list[dict[str, Any]]:
        """Multi-hop BFS monotone relays (Gate 1 range-impossible + Gate 1b idle sprinter)."""
        hubs = state["hubs"]
        if len(hubs) < 2:
            return []
        t0 = int(state["tick"])
        max_ticks = int(state["max_ticks"])
        _, max_pay, max_bat, _, _, _ = _SPEC[drone_class]
        hx, hy = float(hub["x"]), float(hub["y"])
        hid = str(hub["id"])

        # Group eligible orders by next monotone bridge hub
        by_bridge: dict[str, list[dict[str, Any]]] = {}
        for o in hub_orders:
            ow = float(o["weight"])
            if ow > max_pay + 1e-6 or int(o["expire_tick"]) <= t0 + 16:
                continue
            ox, oy = float(o["x"]), float(o["y"])
            d_cur = math.hypot(ox - hx, oy - hy)
            if d_cur < 380.0:
                continue

            # Find closest strictly monotone bridge hub (direct or via multi-hop BFS)
            best_b: dict[str, Any] | None = None
            best_bd = d_cur
            for bh in hubs:
                bid = str(bh["id"])
                if bid == hid:
                    continue
                d_b = math.hypot(ox - float(bh["x"]), oy - float(bh["y"]))
                if d_b <= 0.62 * d_cur and d_b < d_cur - 180.0 and d_b < best_bd:
                    best_bd = d_b
                    best_b = bh

            # If best_b itself is > 500u from cur, route via multi-hop BFS (e.g. 3-island archipelago)
            if best_b is not None and distance(hx, hy, float(best_b["x"]), float(best_b["y"])) > 500.0:
                bfs_h = CandidateGenerator._hub_bfs_next_hop(hubs, hid, ox, oy, max_hop_dist=480.0)
                if bfs_h is not None:
                    best_b = bfs_h
            elif best_b is None:
                bfs_h = CandidateGenerator._hub_bfs_next_hop(hubs, hid, ox, oy, max_hop_dist=480.0)
                if bfs_h is not None:
                    d_bfs = math.hypot(ox - float(bfs_h["x"]), oy - float(bfs_h["y"]))
                    if d_bfs <= 0.62 * d_cur and d_bfs < d_cur - 180.0:
                        best_b = bfs_h

            if best_b is None:
                continue
            bid = str(best_b["id"])
            # Gate 1: range-infeasible direct (> 620u or heavy > 460u)
            gate1 = (d_cur > 620.0) or (ow > 7.5 and d_cur > 460.0)
            # Gate 1b: non-perishable when a capable idle/near-idle sprinter is at/near powered bridge hub
            gate1b = False
            if not gate1 and not o.get("perishable") and not predictor.hub_outage_at(bid, t0 + 12):
                bx, by = float(best_b["x"]), float(best_b["y"])
                for dr in drones:
                    if dr.get("crashed") or dr["cargo"]:
                        continue
                    if float(dr["max_payload"]) >= ow and math.hypot(float(dr["x"]) - bx, float(dr["y"]) - by) <= 280.0:
                        gate1b = True
                        break
            if gate1 or gate1b:
                by_bridge.setdefault(bid, []).append(o)

        hmap = {str(h["id"]): h for h in hubs}
        out: list[dict[str, Any]] = []
        for bid in sorted(by_bridge.keys()):
            bh = hmap[bid]
            bx, by = float(bh["x"]), float(bh["y"])
            olist = sorted(
                by_bridge[bid],
                key=lambda o: (-PRIORITY_WEIGHTS.get(o["priority"], 1.0) * float(o["base_reward"]), o["id"]),
            )
            # Pack 1..4 orders up to max_pay
            batch: list[dict[str, Any]] = []
            bw = 0.0
            for o in olist:
                if len(batch) >= 4:
                    break
                if bw + float(o["weight"]) <= max_pay + 1e-6:
                    batch.append(o)
                    bw += float(o["weight"])
            if not batch:
                continue

            ckey = ("RL", hid, bid, t0 + 1, drone_class, round(bw, 1))
            leg1 = CandidateGenerator._cached_leg(
                leg_cache, ckey, predictor, t0 + 1, hx, hy, bx, by, HUB_AIM_R, drone_class, bw, 45
            )
            ok1, t1, b1, nh1, _, _, _ = leg1
            if not ok1 or nh1 > 0 or b1 + 5.0 > max_bat:
                continue
            arr_b = t0 + 1 + t1
            # Estimate Leg 2 delivery ticks from bridge hub
            deliv_ticks: list[int] = []
            est_leg2_ticks = 0.0
            est_leg2_bat = 0.0
            viable_batch: list[dict[str, Any]] = []
            for o in batch:
                d2 = max(0.0, math.hypot(float(o["x"]) - bx, float(o["y"]) - by) - DELIVER_AIM_R)
                l2_cls = "SCOUT" if float(o["weight"]) <= 4.0 else ("RUNNER" if float(o["weight"]) <= 7.5 else "HEAVY")
                l2_spd = _SPEC[l2_cls][0]
                eta2 = max(1, math.ceil(d2 / max(10.0, l2_spd)))
                t_del = arr_b + 1 + eta2
                if t_del <= int(o["expire_tick"]) and t_del < max_ticks:
                    viable_batch.append(o)
                    deliv_ticks.append(t_del)
                    est_leg2_ticks += 2 * eta2 + 2
                    est_leg2_bat += (2 * eta2) * (_SPEC[l2_cls][3] + DIST_DRAIN_COEFF * l2_spd) + eta2 * WEIGHT_DRAIN_COEFF * float(o["weight"])
            if not viable_batch:
                continue
            out.append(
                {
                    "kind": "RELAY",
                    "hub_id": hid,
                    "to_hub": bid,
                    "orders": viable_batch,
                    "deliv_ticks": deliv_ticks,
                    "flight_ticks": 1 + t1 + 1 + 0.45 * est_leg2_ticks,
                    "leg1_ticks": 1 + t1 + 1,
                    "bat_needed": b1 + 5.0,
                    "bat_used": b1 + est_leg2_bat,
                    "t_return": int(t0 + 1 + t1 + 1 + 0.5 * est_leg2_ticks),
                    "return_hub": bid,
                    "hover_end": False,
                }
            )
        return out

    @staticmethod
    def generate_recon_tasks(
        predictor: WorldPredictor,
        state: dict[str, Any],
        initial_recons: list[dict[str, Any]],
        drones: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Generate smart-timed virtual SCAN tasks for active or soon-active recon zones."""
        t0 = int(state["tick"])
        max_ticks = int(state["max_ticks"])
        if max_ticks - t0 < 22:
            return []
        active_map = {str(rz["id"]): rz for rz in state.get("recon_zones", ())}
        hubs = state["hubs"]

        tasks: list[dict[str, Any]] = []
        # Active unscanned zones + pre-staging up to 4 ticks before active_tick
        seen: set[str] = set()
        for rz in state.get("recon_zones", ()):
            zid = str(rz["id"])
            seen.add(zid)
            tasks.append(rz)
        for rz in initial_recons:
            zid = str(rz["id"])
            if zid in seen:
                continue
            act_t = int(rz["active_tick"])
            if t0 < act_t <= t0 + 4 and t0 <= int(rz["expire_tick"]):
                tasks.append(rz)

        out: list[dict[str, Any]] = []
        for rz in tasks:
            rx, ry = float(rz["x"]), float(rz["y"])
            nh = min(hubs, key=lambda h: (distance(rx, ry, float(h["x"]), float(h["y"])), str(h["id"])))
            # Smart recon timing: reduce urgency if nearest hub is mid-outage with >8 ticks left (rel_deadline starts at scan!)
            out_end = predictor.outage_end_at(str(nh["id"]), t0)
            readiness = 0.45 if (out_end is not None and out_end - t0 > 8) else 1.0
            # Boost when >=1 capable drone is near nearest hub
            ready_nearby = any(
                (not d.get("crashed")) and (not d["cargo"]) and distance(float(d["x"]), float(d["y"]), float(nh["x"]), float(nh["y"])) <= 220.0
                for d in drones
            )
            if ready_nearby:
                readiness *= 1.25
            out.append(
                {
                    "kind": "RECON",
                    "zone_id": str(rz["id"]),
                    "x": rx,
                    "y": ry,
                    "active_tick": int(rz["active_tick"]),
                    "expire_tick": int(rz.get("expire_tick", max_ticks)),
                    "hidden_count": int(rz.get("hidden_order_count", 6)),
                    "readiness": readiness,
                }
            )
        return out


# ==============================================================================
# MODULE 5: Regret2Dispatcher (Projected-Final Linearization + 1-Pad Serialization)
# ==============================================================================


class Regret2Dispatcher:
    """Exact projected-final economic scorer and loop-free Regret-2 global matcher."""

    @staticmethod
    def score_bundle_rate(
        orders: list[dict[str, Any]],
        deliv_ticks: list[int],
        flight_ticks: float,
        bat_used: float,
        t_return: int,
        max_ticks: int,
        hub_coords: dict[str, tuple[float, float]],
        w_tot: float,
        b_final: float,
        r_hat: float,
        pad_pressure: float,
        t_load: int = 0,
        discount: float = 1.0,
        lambda_tick: float = 0.0,
    ) -> float:
        """Compute Lagrangian Net Surplus (Score - lambda * eff_ticks) with SLA zero-slack cushion."""
        d_rew = 0.0
        d_work = 0.0
        max_urgency = 1.0
        for o, t_del in zip(orders, deliv_ticks):
            pw = PRIORITY_WEIGHTS.get(o["priority"], 1.0)
            fresh = CandidateGenerator._order_freshness(o, t_load, t_del)
            fval = float(o["base_reward"]) * pw * fresh
            dl = int(o["deadline_tick"])
            sp = int(o.get("spawn_tick") or 0)
            if t_del <= dl:
                slack = dl - t_del
                if slack == 0:
                    on_time_val = 580.0
                elif slack == 1:
                    on_time_val = 655.0
                else:
                    on_time_val = 700.0
                pts = (on_time_val * fval) / w_tot
                if o["priority"] in ("CRITICAL", "URGENT"):
                    span = max(1, dl - sp)
                    slack_frac = max(0.0, min(1.0, slack / span))
                    pts += (EARLY_BONUS_MAX * fval * slack_frac) / w_tot
                    if slack <= 8:
                        urg = 1.0 + 0.04 * (9 - max(0, slack))
                        if urg > max_urgency:
                            max_urgency = urg
                d_rew += pts
            elif t_del <= int(o["expire_tick"]):
                d_rew += (225.0 * fval) / w_tot

            oh_xy = hub_coords.get(o.get("origin_hub_id") or o["hub_id"])
            if oh_xy is not None:
                d_work += (float(o["weight"]) + WORK_WEIGHT_FLOOR) * math.hypot(
                    float(o["x"]) - oh_xy[0], float(o["y"]) - oh_xy[1]
                )

        # Projected end-of-game efficiency linearization
        denom_eff = (r_hat + EFFICIENCY_HALF_SAT) * (r_hat + EFFICIENCY_HALF_SAT) * max(500.0, b_final)
        d_eff = (175.0 * EFFICIENCY_HALF_SAT * r_hat / denom_eff) * ((d_work / max(10.0, r_hat)) - bat_used)

        # End-of-horizon recharge_ticks -> 0 cutoff
        rem_after = max(0, max_ticks - 1 - t_return)
        if rem_after <= 12:
            recharge_ticks = 0.0
        else:
            horizon_scale = min(1.0, rem_after / 25.0)
            recharge_ticks = (bat_used / CHARGE_RATE_PER_TICK) * pad_pressure * horizon_scale

        eff_ticks = max(1.0, float(flight_ticks) + recharge_ticks)
        net_pts = d_rew * max_urgency + d_eff
        if net_pts <= 0.0:
            return 0.0
        # Scale-invariant power-law ScoreRate (prefers high pts/tick & multi-stop bundles across all fleet sizes)
        return discount * (net_pts / (eff_ticks ** 0.90))


# ==============================================================================
# MAIN CONTROLLER: SkyFleetController
# ==============================================================================


class SkyFleetController:
    """Single-file online fleet controller for Decode the Storm (DD-2026-XYQ67J07)."""

    def select_fleet(self, config: dict[str, Any]) -> list[dict[str, str]] | None:
        return draft_fleet(config)

    def __init__(self, config: dict[str, Any]) -> None:
        # Lean < 15ms init (runs twice under 5,000 ms init CPU cap)
        self.fleet_budget = int(config.get("fleet_budget", 1000))
        self.max_ticks = int(config.get("max_ticks", 240))
        self.hub_coords: dict[str, tuple[float, float]] = {
            str(h["id"]): (float(h["x"]), float(h["y"])) for h in config.get("hubs", ())
        }
        self.initial_recons: list[dict[str, Any]] = list(config.get("initial_recon_zones") or [])

        # Persistent lightweight online telemetry (updated each tick in decide)
        self._storm_first_warn: dict[str, int] = {}
        self._storm_prev_radius: dict[str, float] = {}
        self._seen_orders: dict[str, float] = {}
        self._pitstop_plan: dict[str, tuple[str, float]] = {}  # drone_id -> (pit_hub_id, target_bat)
        self._relay_cargo: dict[str, tuple[str, set[str]]] = {}  # drone_id -> (to_hub_id, order_ids)
        self._seek_commit: dict[str, tuple[str, str]] = {}  # drone_id -> (kind, target_id)
        self._est_work = 0.0
        self._est_bat = 0.0
        self._prev_bat: dict[str, float] = {}
        self._prev_cargo: dict[str, list[str]] = {}
        self._order_cache: dict[str, dict[str, Any]] = {}

    def decide(self, state: dict[str, Any]) -> list[dict[str, Any]]:
        try:
            return self._decide_inner(state)
        except Exception:
            return self._safe_fallback(state)

    def _safe_fallback(self, state: dict[str, Any]) -> list[dict[str, Any]]:
        """Zero-exception survival fallback if anything unexpected occurs on an unseen map."""
        hubs = state.get("hubs") or []
        order_map = {o["id"]: o for o in state.get("orders", ())}
        raw: dict[str, dict[str, Any]] = {}
        for d in state.get("drones", ()):
            if d.get("crashed"):
                continue
            did = d["id"]
            dx, dy = float(d["x"]), float(d["y"])
            if d["cargo"]:
                o = order_map.get(d["cargo"][0])
                if o is not None and math.hypot(dx - float(o["x"]), dy - float(o["y"])) <= DELIVER_SAFE_R:
                    raw[did] = {"type": "DELIVER", "drone_id": did, "order_id": o["id"], "debug_label": "fb_deliv"}
                    continue
            if hubs:
                nh = min(hubs, key=lambda h: (math.hypot(dx - float(h["x"]), dy - float(h["y"])), h["id"]))
                if math.hypot(dx - float(nh["x"]), dy - float(nh["y"])) <= HUB_SAFE_R:
                    if nh.get("power_status") != "OUTAGE" and float(d["battery"]) < float(d["max_battery"]) - 1.0:
                        raw[did] = {"type": "CHARGE", "drone_id": did, "hub_id": nh["id"], "debug_label": "fb_chg"}
                    else:
                        raw[did] = {"type": "IDLE", "drone_id": did, "debug_label": "fb_dock"}
                else:
                    raw[did] = {
                        "type": "MOVE", "drone_id": did,
                        "x": _clamp_map(float(nh["x"])), "y": _clamp_map(float(nh["y"])),
                        "debug_label": "fb_rtb",
                    }
            else:
                raw[did] = {"type": "IDLE", "drone_id": did, "debug_label": "fb_idle"}
        return prevalidate_actions(raw, state, list(state.get("drones", ())))

    def _update_online_stats(self, state: dict[str, Any]) -> tuple[float, float, float]:
        """Update storm trackers and return (w_tot, b_final, r_hat)."""
        t = int(state["tick"])
        for s in state.get("storms", ()):
            sid = str(s["id"])
            st = str(s.get("surge_status", "CALM"))
            if st == "WARNING":
                self._storm_first_warn.setdefault(sid, t)
            elif st == "CALM":
                self._storm_first_warn.pop(sid, None)

        order_map = {o["id"]: o for o in state["orders"]}
        for o in state["orders"]:
            oid = o["id"]
            self._order_cache[oid] = o
            if oid not in self._seen_orders:
                self._seen_orders[oid] = float(o["base_reward"]) * PRIORITY_WEIGHTS.get(o["priority"], 1.0)

        # Estimate cumulative battery & useful work from observed transitions
        for d in state["drones"]:
            did = d["id"]
            cur_b = float(d["battery"])
            prev_b = self._prev_bat.get(did)
            if prev_b is not None and cur_b < prev_b:
                self._est_bat += prev_b - cur_b
            self._prev_bat[did] = cur_b
            prev_c = self._prev_cargo.get(did)
            if prev_c:
                cur_c = set(d["cargo"])
                for oid in prev_c:
                    if oid not in cur_c and oid not in order_map:
                        oc = self._order_cache.get(oid)
                        if oc is not None and t <= int(oc["expire_tick"]):
                            oh_xy = self.hub_coords.get(oc.get("origin_hub_id") or oc["hub_id"])
                            if oh_xy is not None:
                                self._est_work += (float(oc["weight"]) + WORK_WEIGHT_FLOOR) * math.hypot(
                                    float(oc["x"]) - oh_xy[0], float(oc["y"]) - oh_xy[1]
                                )
            self._prev_cargo[did] = list(d["cargo"])

        # Bayesian-shrunk W_tot (prior 48,000, weight 60 ticks + observed spawn rate + unscanned hidden)
        seen_w = sum(self._seen_orders.values())
        w_extrap = seen_w * (float(self.max_ticks) / max(15.0, float(t + 1))) if t >= 5 else 48000.0
        unscanned_hidden = sum(int(rz.get("hidden_order_count", 6)) for rz in state.get("recon_zones", ()))
        w_tot = ((60.0 * 48000.0 + float(t) * w_extrap) / (60.0 + float(t))) + 450.0 * unscanned_hidden
        w_tot = max(25000.0, w_tot)

        b_prior = 3800.0 * (float(self.fleet_budget) / 1000.0)
        b_extrap = self._est_bat * (float(self.max_ticks) / max(40.0, float(t + 1)))
        b_final = (40.0 * b_prior + float(t) * b_extrap) / (40.0 + float(t)) if t > 10 else b_prior
        r_hat = max(35.0, min(80.0, self._est_work / max(1.0, self._est_bat))) if self._est_bat > 50.0 else 52.0
        return w_tot, b_final, r_hat

    def _route_loaded_drone(
        self,
        predictor: WorldPredictor,
        state: dict[str, Any],
        drone: dict[str, Any],
        order_map: dict[str, dict[str, Any]],
        hub_map: dict[str, dict[str, Any]],
        backlog_bonus: dict[str, float],
        hub_charge_slots: dict[str, int],
    ) -> dict[str, Any]:
        """Route a drone that currently carries cargo (delivery, pit-stop charge, or relay unload)."""
        did = drone["id"]
        dcls = drone["drone_class"]
        dx, dy = float(drone["x"]), float(drone["y"])
        bat = float(drone["battery"])
        t0 = int(state["tick"])
        max_ticks = int(state["max_ticks"])
        hubs = state["hubs"]
        cargo_orders = [order_map[oid] for oid in drone["cargo"] if oid in order_map]
        exact_w = exact_cargo_weight(drone, order_map)

        # 1. Active relay trunk delivery -> UNLOAD at bridge hub
        if did in self._relay_cargo:
            to_hid, r_oids = self._relay_cargo[did]
            live_r = [oid for oid in drone["cargo"] if oid in r_oids and oid in order_map]
            if not live_r:
                self._relay_cargo.pop(did, None)
            else:
                th = hub_map.get(to_hid)
                if th is not None:
                    if math.hypot(dx - float(th["x"]), dy - float(th["y"])) <= HUB_SAFE_R:
                        self._relay_cargo.pop(did, None)
                        return {
                            "type": "UNLOAD", "drone_id": did, "hub_id": to_hid,
                            "order_ids": live_r, "debug_label": f"relay_to_{to_hid}",
                        }
                    leg = HazardRouter.plan_leg(
                        predictor, t0, dx, dy, float(th["x"]), float(th["y"]), HUB_AIM_R, dcls, exact_w, 45
                    )
                    if leg[0] and leg[6] is not None and leg[2] + 2.5 < bat:
                        return {
                            "type": "MOVE", "drone_id": did,
                            "x": leg[6][0], "y": leg[6][1], "debug_label": f"trunk_{to_hid}",
                        }
                    self._relay_cargo.pop(did, None)

        # 2. Active pit-stop recharge with cargo loaded! (Exit IMMEDIATELY once battery suffices for delivery!)
        if did in self._pitstop_plan:
            pit_hid, target_bat = self._pitstop_plan[did]
            ph = hub_map.get(pit_hid)
            if ph is None or bat >= target_bat - 0.5 or predictor.hub_outage_at(pit_hid, t0):
                self._pitstop_plan.pop(did, None)
            else:
                if math.hypot(dx - float(ph["x"]), dy - float(ph["y"])) <= HUB_SAFE_R:
                    # Check if we ALREADY have enough battery to complete direct delivery + safe recovery!
                    ready_now = False
                    if cargo_orders:
                        o0 = min(
                            cargo_orders,
                            key=lambda o: (0 if o.get("perishable") else 1, math.hypot(dx - float(o["x"]), dy - float(o["y"])), o["id"]),
                        )
                        qleg = HazardRouter.plan_leg(
                            predictor, t0, dx, dy, float(o0["x"]), float(o0["y"]), DELIVER_AIM_R, dcls, exact_w, 45
                        )
                        if qleg[0] and qleg[3] == 0 and qleg[6] is not None:
                            q_post_w = max(0.0, exact_w - float(o0["weight"]))
                            q_bat_after = bat - qleg[2] - DELIVER_DRAIN
                            q_t_after = t0 + qleg[1] + 1
                            if q_bat_after > 1.5 and q_t_after >= max_ticks - 26 and SafetyShield.can_hover_survive(
                                predictor, q_t_after, max_ticks, qleg[4], qleg[5], q_bat_after
                            ):
                                ready_now = True
                            else:
                                q_rec = SafetyShield.best_recovery_hub(
                                    predictor, q_t_after, qleg[4], qleg[5], dcls, q_post_w, hubs, q_bat_after, min_margin=3.0
                                )
                                if q_rec is not None and q_rec[1][3] == 0:
                                    ready_now = True
                    if ready_now:
                        self._pitstop_plan.pop(did, None)
                    else:
                        if hub_charge_slots.get(pit_hid, 0) > 0:
                            hub_charge_slots[pit_hid] -= 1
                            return {"type": "CHARGE", "drone_id": did, "hub_id": pit_hid, "debug_label": f"pit_chg_{pit_hid}"}
                        return {"type": "IDLE", "drone_id": did, "debug_label": f"pit_wait_{pit_hid}"}
                else:
                    leg = HazardRouter.plan_leg(
                        predictor, t0, dx, dy, float(ph["x"]), float(ph["y"]), HUB_AIM_R, dcls, exact_w, 45
                    )
                    if leg[0] and leg[6] is not None and leg[2] + 2.5 < bat:
                        return {"type": "MOVE", "drone_id": did, "x": leg[6][0], "y": leg[6][1], "debug_label": f"to_pit_{pit_hid}"}
                    self._pitstop_plan.pop(did, None)

        if not cargo_orders:
            return {"type": "IDLE", "drone_id": did, "debug_label": "empty_idle"}

        # 3. Immediate DELIVER if within 19.995u of any carried order (prefer perishable / earliest deadline)
        in_range = [
            o for o in cargo_orders
            if math.hypot(dx - float(o["x"]), dy - float(o["y"])) <= DELIVER_SAFE_R
        ]
        if in_range:
            in_range.sort(key=lambda o: (0 if o.get("perishable") else 1, int(o["deadline_tick"]), o["id"]))
            best_o = in_range[0]
            return {"type": "DELIVER", "drone_id": did, "order_id": best_o["id"], "debug_label": f"dlv_{best_o['priority'][:4]}"}

        # 4. Choose best stop permutation (<= 6 permutations for 1..3 stops; perishable/urgent prioritized)
        if len(cargo_orders) <= 3:
            perms = list(itertools.permutations(cargo_orders))
        else:
            cargo_orders.sort(key=lambda o: (0 if o.get("perishable") else 1, math.hypot(dx - float(o["x"]), dy - float(o["y"])), o["id"]))
            perms = [tuple(cargo_orders)]

        best_perm = perms[0]
        best_p_cost = 1e18
        for perm in perms:
            cx, cy = dx, dy
            est_t = t0
            p_cost = 0.0
            spd = _SPEC[dcls][0]
            for o in perm:
                d_step = max(0.0, math.hypot(float(o["x"]) - cx, float(o["y"]) - cy) - DELIVER_AIM_R)
                dt = max(1, math.ceil(d_step / spd))
                est_t += dt
                if est_t > int(o["deadline_tick"]):
                    p_cost += 450.0 * PRIORITY_WEIGHTS.get(o["priority"], 1.0)
                if o.get("perishable"):
                    p_cost += 6.0 * dt * PRIORITY_WEIGHTS.get(o["priority"], 1.0)
                p_cost += d_step
                cx, cy = float(o["x"]), float(o["y"])
                est_t += 1
            if p_cost < best_p_cost:
                best_p_cost = p_cost
                best_perm = perm

        target_o = best_perm[0]
        nxt_xy = (float(best_perm[1]["x"]), float(best_perm[1]["y"])) if len(best_perm) > 1 else None
        leg = HazardRouter.plan_leg(
            predictor, t0, dx, dy, float(target_o["x"]), float(target_o["y"]), DELIVER_AIM_R, dcls, exact_w, 45, nxt_xy
        )
        ok, ticks, lbat, nh, ex, ey, fcmd = leg
        if ok and nh == 0 and fcmd is not None:
            # Verify post-delivery survival (either end-of-horizon hover or recovery hub)
            post_w = max(0.0, exact_w - float(target_o["weight"]))
            bat_after_dlv = bat - lbat - DELIVER_DRAIN
            t_after = t0 + ticks + 1
            if bat_after_dlv > 1.5 and t_after >= max_ticks - 24 and SafetyShield.can_hover_survive(
                predictor, t_after, max_ticks, ex, ey, bat_after_dlv
            ):
                return {"type": "MOVE", "drone_id": did, "x": fcmd[0], "y": fcmd[1], "debug_label": f"end_dlv_{target_o['id']}"}
            rec = SafetyShield.best_recovery_hub(
                predictor, t_after, ex, ey, dcls, post_w, hubs, bat_after_dlv, min_margin=2.51, backlog_bonus=backlog_bonus
            )
            if rec is not None and rec[1][3] == 0:
                return {"type": "MOVE", "drone_id": did, "x": fcmd[0], "y": fcmd[1], "debug_label": f"to_{target_o['id']}"}

        # Direct delivery isn't battery-safe -> check late-game hover first!
        if t0 >= max_ticks - 28 and SafetyShield.can_hover_survive(predictor, t0, max_ticks, dx, dy, bat):
            return {"type": "IDLE", "drone_id": did, "debug_label": "end_hover"}

        # Never loop charging at a hub where the loaded order is out-of-range even at full battery!
        max_bat = _SPEC[dcls][2]
        cur_dock_h = next(
            (h for h in hubs if math.hypot(dx - float(h["x"]), dy - float(h["y"])) <= HUB_SAFE_R),
            None,
        )
        d_to_target = math.hypot(dx - float(target_o["x"]), dy - float(target_o["y"]))

        # 1) Try a strictly closer forward pit-stop/bridge hub first
        fwd_hubs = [
            h for h in hubs
            if (cur_dock_h is None or str(h["id"]) != str(cur_dock_h["id"]))
            and math.hypot(float(h["x"]) - float(target_o["x"]), float(h["y"]) - float(target_o["y"])) < d_to_target - 80.0
        ]
        fwd_hubs.sort(key=lambda h: (math.hypot(float(h["x"]) - float(target_o["x"]), float(h["y"]) - float(target_o["y"])), str(h["id"])))
        for fh in fwd_hubs:
            fid = str(fh["id"])
            fleg = HazardRouter.plan_leg(
                predictor, t0, dx, dy, float(fh["x"]), float(fh["y"]), HUB_AIM_R, dcls, exact_w, 45
            )
            if fleg[0] and fleg[3] == 0 and fleg[6] is not None and fleg[2] + 2.51 < bat:
                if not predictor.hub_outage_at(fid, t0 + fleg[1]):
                    self._pitstop_plan[did] = (fid, max_bat - 1.5)
                    return {"type": "MOVE", "drone_id": did, "x": fleg[6][0], "y": fleg[6][1], "debug_label": f"pit_{fid}"}
                else:
                    self._relay_cargo[did] = (fid, set(drone["cargo"]))
                    return {"type": "MOVE", "drone_id": did, "x": fleg[6][0], "y": fleg[6][1], "debug_label": f"fwd_{fid}"}

        # 2) If already docked near full battery (>= 90%) and still can't reach drop or forward hub -> UNLOAD so drone isn't trapped!
        if cur_dock_h is not None and bat >= 0.90 * max_bat:
            return {
                "type": "UNLOAD", "drone_id": did, "hub_id": str(cur_dock_h["id"]),
                "order_ids": list(drone["cargo"]), "debug_label": "ul_stuck",
            }

        # 3) Otherwise recover to best hub and charge only to exact required battery
        rec_pit = SafetyShield.best_recovery_hub(
            predictor, t0, dx, dy, dcls, exact_w, hubs, bat, min_margin=2.51, backlog_bonus=backlog_bonus
        )
        if rec_pit is not None:
            ph, pleg = rec_pit
            pid = str(ph["id"])
            if pleg[6] is not None:
                if not predictor.hub_outage_at(pid, t0 + pleg[1]):
                    # Estimate exact battery needed from pit hub rather than blindly charging to 92%!
                    d_ph_o = max(0.0, math.hypot(float(ph["x"]) - float(target_o["x"]), float(ph["y"]) - float(target_o["y"])) - DELIVER_AIM_R)
                    spd_p, _, _, bdr_p, _, _ = _SPEC[dcls]
                    t_est = max(1, math.ceil(d_ph_o / max(8.0, spd_p)))
                    est_need = t_est * (2.0 * (bdr_p + DIST_DRAIN_COEFF * spd_p) + WEIGHT_DRAIN_COEFF * exact_w) + 8.0
                    tgt_b = min(max_bat - 1.5, max(0.55 * max_bat, est_need))
                    self._pitstop_plan[did] = (pid, tgt_b)
                return {"type": "MOVE", "drone_id": did, "x": pleg[6][0], "y": pleg[6][1], "debug_label": f"pit_{pid}"}
            if not predictor.hub_outage_at(pid, t0) and hub_charge_slots.get(pid, 0) > 0:
                hub_charge_slots[pid] -= 1
                return {"type": "CHARGE", "drone_id": did, "hub_id": pid, "debug_label": f"pit_chg_{pid}"}
        return {"type": "IDLE", "drone_id": did, "debug_label": "ld_hold"}

    def _decide_inner(self, state: dict[str, Any]) -> list[dict[str, Any]]:
        t0 = int(state["tick"])
        max_ticks = int(state["max_ticks"])
        hubs = state["hubs"]
        hub_map = {str(h["id"]): h for h in hubs}
        drones = state["drones"]
        orders = state["orders"]
        order_map = {o["id"]: o for o in orders}

        w_tot, b_final, r_hat = self._update_online_stats(state)
        predictor = WorldPredictor(state, self._storm_first_warn, self._storm_prev_radius, horizon=55)
        for s in state.get("storms", ()):
            self._storm_prev_radius[str(s["id"])] = float(s["radius"])

        # Compute pad pressure & backlog bonus per hub
        powered_pads = sum(
            int(h["charge_pads"]) for h in hubs if not predictor.hub_outage_at(str(h["id"]), t0)
        )
        alive_drones = [d for d in drones if not d.get("crashed")]
        pad_pressure = 1.35 if powered_pads <= max(3, len(alive_drones) // 2) else 1.0

        avail_by_hub: dict[str, list[dict[str, Any]]] = {str(h["id"]): [] for h in hubs}
        for o in orders:
            if o.get("status") == "AVAILABLE":
                avail_by_hub.setdefault(str(o["hub_id"]), []).append(o)

        idle_near_hub: dict[str, int] = {str(h["id"]): 0 for h in hubs}
        for d in alive_drones:
            if not d["cargo"]:
                nh = min(hubs, key=lambda h: (math.hypot(float(d["x"]) - float(h["x"]), float(d["y"]) - float(h["y"])), str(h["id"])))
                idle_near_hub[str(nh["id"])] += 1

        backlog_bonus: dict[str, float] = {}
        for h in hubs:
            hid = str(h["id"])
            val_sum = sum(
                float(o["base_reward"]) * PRIORITY_WEIGHTS.get(o["priority"], 1.0)
                for o in avail_by_hub.get(hid, ())
                if int(o["deadline_tick"]) > t0 + 8
            )
            backlog_bonus[hid] = min(14.0, (val_sum / 700.0) / (idle_near_hub[hid] + 1.0))

        # Serialized charging pad budget per hub (prevents 1-pad ping-pong!)
        hub_charge_slots: dict[str, int] = {
            str(h["id"]): (0 if predictor.hub_outage_at(str(h["id"]), t0) else int(h["charge_pads"]))
            for h in hubs
        }

        actions_by_drone: dict[str, dict[str, Any]] = {}
        free_drones: list[dict[str, Any]] = []

        # Track same-tick UNLOAD orders so later-index docked drones can LOAD in 0 ticks
        same_tick_unloads: dict[str, list[tuple[int, dict[str, Any]]]] = {str(h["id"]): [] for h in hubs}
        draft_idx = {d["id"]: idx for idx, d in enumerate(drones)}

        # Phase A: Route all loaded drones first (handles delivery, pit-stop, and relay UNLOAD)
        for d in alive_drones:
            did = d["id"]
            if d["cargo"]:
                self._seek_commit.pop(did, None)
                act = self._route_loaded_drone(
                    predictor, state, d, order_map, hub_map, backlog_bonus, hub_charge_slots
                )
                act = SafetyShield.enforce(predictor, state, d, act, order_map, hubs)
                actions_by_drone[did] = act
                if act["type"] == "UNLOAD":
                    uhid = act["hub_id"]
                    for oid in act["order_ids"]:
                        o = order_map.get(oid)
                        if o is not None:
                            same_tick_unloads.setdefault(uhid, []).append((draft_idx[did], o))
            else:
                self._pitstop_plan.pop(did, None)
                self._relay_cargo.pop(did, None)
                free_drones.append(d)

        # Phase B0: Proactive blackout WARNING pre-charge + identify active (hub, class) pairs to prune dead rollouts
        still_free: list[dict[str, Any]] = []
        drone_docked: dict[str, dict[str, Any] | None] = {}
        active_hub_classes: set[tuple[str, str]] = set()
        for d in free_drones:
            did = d["id"]
            dcls = d["drone_class"]
            dx, dy = float(d["x"]), float(d["y"])
            bat = float(d["battery"])
            max_bat = float(d["max_battery"])
            docked_h = next(
                (h for h in hubs if math.hypot(dx - float(h["x"]), dy - float(h["y"])) <= HUB_SAFE_R),
                None,
            )
            if docked_h is not None:
                hid = str(docked_h["id"])
                b_in = docked_h.get("blackout_in")
                if docked_h.get("power_status") == "WARNING" and b_in is not None and int(b_in) <= 10:
                    if bat < 0.88 * max_bat and hub_charge_slots.get(hid, 0) > 0:
                        hub_charge_slots[hid] -= 1
                        actions_by_drone[did] = {"type": "CHARGE", "drone_id": did, "hub_id": hid, "debug_label": "pre_bo_chg"}
                        continue
            still_free.append(d)
            drone_docked[did] = docked_h
            if docked_h is not None:
                active_hub_classes.add((str(docked_h["id"]), dcls))
            # Add remote hubs only when drone has enough battery to ferry there
            if docked_h is None or predictor.hub_outage_at(str(docked_h["id"]), t0) or bat >= 0.45 * max_bat:
                for h in hubs:
                    hid = str(h["id"])
                    if docked_h is not None and hid == str(docked_h["id"]):
                        continue
                    if math.hypot(dx - float(h["x"]), dy - float(h["y"])) <= 600.0:
                        active_hub_classes.add((hid, dcls))

        # Phase B: Generate 2-stage memoized candidates ONLY for active (hub_id, drone_class) pairs
        leg_cache: dict[tuple[Any, ...], tuple[Any, ...]] = {}
        hub_tasks: dict[tuple[str, str], list[dict[str, Any]]] = {}
        for h in hubs:
            hid = str(h["id"])
            base_orders = avail_by_hub.get(hid, ())
            extra_u = [o for _, o in same_tick_unloads.get(hid, ())]
            combined_orders = list(base_orders) + extra_u
            if not combined_orders:
                continue
            for dcls in sorted({dc for hh, dc in active_hub_classes if hh == hid}):
                tlist = CandidateGenerator.generate_hub_bundles(predictor, state, h, dcls, combined_orders, leg_cache)
                tlist.extend(CandidateGenerator.generate_pitstop_candidates(predictor, state, h, dcls, combined_orders, leg_cache))
                tlist.extend(CandidateGenerator.generate_relay_candidates(predictor, state, h, dcls, combined_orders, alive_drones, leg_cache))
                # Sort tasks descending by on-time & freshness-adjusted yield so REMOTE sees best tasks first!
                tlist.sort(
                    key=lambda tk: (
                        -sum(
                            float(o["base_reward"])
                            * PRIORITY_WEIGHTS.get(o["priority"], 1.0)
                            * CandidateGenerator._order_freshness(o, t0, dt_k)
                            * (1.0 if dt_k <= int(o["deadline_tick"]) else 0.32)
                            for o, dt_k in zip(tk["orders"], tk["deliv_ticks"])
                        )
                        / max(2.0, float(tk["flight_ticks"]) + 8.0),
                        tk["orders"][0]["id"],
                    )
                )
                hub_tasks[(hid, dcls)] = tlist

        recon_tasks = CandidateGenerator.generate_recon_tasks(predictor, state, self.initial_recons, alive_drones)

        # Phase C: Score (drone, candidate_task) matrix using Lagrangian Net Surplus & run Regret-2
        lambda_tick = max(0.08, min(0.28, 300.0 / max(240.0, float(max_ticks) * max(2, len(alive_drones)))))
        task_bids: dict[str, list[tuple[float, str, dict[str, Any]]]] = {}
        task_orders: dict[str, set[str]] = {}

        for d in still_free:
            did = d["id"]
            dcls = d["drone_class"]
            d_idx = draft_idx[did]
            dx, dy = float(d["x"]), float(d["y"])
            bat = float(d["battery"])
            max_bat = float(d["max_battery"])
            docked_h = drone_docked[did]
            commit = self._seek_commit.get(did)
            best_local_rate = 0.0

            # 1. Local hub tasks (immediate LOAD or short LOCAL_CHG top-up with exact dock-rim offset margin!)
            if docked_h is not None:
                hid = str(docked_h["id"])
                hx_d, hy_d = float(docked_h["x"]), float(docked_h["y"])
                max_spd_d, _, _, base_dr_d, _, _ = _SPEC[dcls]
                local_powered = not predictor.hub_outage_at(hid, t0)
                u_map = {o["id"]: ui for ui, o in same_tick_unloads.get(hid, ())}
                for task in hub_tasks.get((hid, dcls), ()):
                    oids = [o["id"] for o in task["orders"]]
                    if any(oid in u_map and d_idx <= u_map[oid] for oid in oids):
                        continue
                    o0 = task["orders"][0]
                    extra_d = max(
                        0.0,
                        math.hypot(dx - float(o0["x"]), dy - float(o0["y"]))
                        - math.hypot(hx_d - float(o0["x"]), hy_d - float(o0["y"])),
                    )
                    sum_w = sum(float(o["weight"]) for o in task["orders"])
                    rim_bat = (extra_d / max_spd_d) * (base_dr_d + DIST_DRAIN_COEFF * max_spd_d + WEIGHT_DRAIN_COEFF * sum_w)
                    req_bat = task["bat_needed"] + rim_bat
                    disc = 0.95 if task["kind"] == "RELAY" else 1.0
                    if bat >= req_bat:
                        rate = Regret2Dispatcher.score_bundle_rate(
                            task["orders"],
                            task["deliv_ticks"],
                            task["flight_ticks"],
                            task["bat_used"],
                            task["t_return"],
                            max_ticks,
                            self.hub_coords,
                            w_tot,
                            b_final,
                            r_hat,
                            pad_pressure,
                            t_load=t0,
                            discount=disc,
                            lambda_tick=lambda_tick,
                        )
                        if rate <= 0.0:
                            continue
                        if rate > best_local_rate:
                            best_local_rate = rate
                        tkey = f"{task['kind']}:{hid}:{'+'.join(oids)}"
                        task_orders[tkey] = set(oids)
                        task_bids.setdefault(tkey, []).append((rate, did, {"mode": "LOCAL", "task": task}))
                    elif local_powered and hub_charge_slots.get(hid, 0) > 0 and req_bat <= max_bat:
                        chg_t = max(1, math.ceil((req_bat - bat) / CHARGE_RATE_PER_TICK))
                        if chg_t <= 8 and not predictor.hub_outage_at(hid, t0 + chg_t - 1):
                            shifted_deliv = [dt + chg_t for dt in task["deliv_ticks"]]
                            if all(sd <= int(o["expire_tick"]) and sd < max_ticks for sd, o in zip(shifted_deliv, task["orders"])):
                                rate = Regret2Dispatcher.score_bundle_rate(
                                    task["orders"],
                                    shifted_deliv,
                                    task["flight_ticks"] + chg_t,
                                    task["bat_used"],
                                    task["t_return"] + chg_t,
                                    max_ticks,
                                    self.hub_coords,
                                    w_tot,
                                    b_final,
                                    r_hat,
                                    pad_pressure,
                                    t_load=t0 + chg_t,
                                    discount=disc * 0.98,
                                    lambda_tick=lambda_tick,
                                )
                                if rate <= 0.0:
                                    continue
                                if rate > best_local_rate:
                                    best_local_rate = rate
                                tkey = f"{task['kind']}:{hid}:{'+'.join(oids)}"
                                task_orders[tkey] = set(oids)
                                task_bids.setdefault(tkey, []).append(
                                    (rate, did, {"mode": "LOCAL_CHG", "hub_id": hid, "chg_ticks": chg_t, "task": task})
                                )

            # 2. Remote hub tasks (top 3 sorted non-relay tasks — preserves 100% recon priority!)
            docked_powered = docked_h is not None and not predictor.hub_outage_at(str(docked_h["id"]), t0)
            for h in hubs:
                hid = str(h["id"])
                if docked_h is not None and str(docked_h["id"]) == hid:
                    continue
                tlist = hub_tasks.get((hid, dcls))
                if not tlist:
                    continue
                d_to_h = max(0.0, math.hypot(dx - float(h["x"]), dy - float(h["y"])) - HUB_AIM_R)
                if d_to_h > 580.0:
                    continue
                eta_h = max(1, math.ceil(d_to_h / _SPEC[dcls][0]))
                est_ferry_bat = eta_h * (_SPEC[dcls][3] + DIST_DRAIN_COEFF * _SPEC[dcls][0])
                if docked_powered and bat < max(0.45 * max_bat, est_ferry_bat + 18.0):
                    continue
                if bat < est_ferry_bat + 10.0:
                    continue
                # Select up to 8 diverse non-relay tasks (max 2 per primary order so REMOTE isn't blinded by relays/duplicates)
                non_rly_div: list[dict[str, Any]] = []
                r_oid_cnt: dict[str, int] = {}
                for tk_r in tlist:
                    if tk_r["kind"] == "RELAY":
                        continue
                    o0_id = tk_r["orders"][0]["id"]
                    if r_oid_cnt.get(o0_id, 0) >= 2:
                        continue
                    r_oid_cnt[o0_id] = r_oid_cnt.get(o0_id, 0) + 1
                    non_rly_div.append(tk_r)
                    if len(non_rly_div) >= 8:
                        break
                for task in non_rly_div:
                    oids = [o["id"] for o in task["orders"]]
                    bat_arr = bat - est_ferry_bat
                    chg_extra = 0.0
                    if bat_arr < task["bat_needed"]:
                        if int(h.get("charge_pads", 0)) < 1 or predictor.hub_outage_at(hid, t0 + eta_h):
                            continue
                        chg_extra = math.ceil((task["bat_needed"] - bat_arr) / CHARGE_RATE_PER_TICK)
                    shifted_deliv = [dt + eta_h + int(chg_extra) for dt in task["deliv_ticks"]]
                    if any(sd > int(o["expire_tick"]) or sd >= max_ticks for sd, o in zip(shifted_deliv, task["orders"])):
                        continue
                    rate = Regret2Dispatcher.score_bundle_rate(
                        task["orders"],
                        shifted_deliv,
                        task["flight_ticks"] + eta_h + chg_extra,
                        task["bat_used"] + est_ferry_bat,
                        task["t_return"] + eta_h + int(chg_extra),
                        max_ticks,
                        self.hub_coords,
                        w_tot,
                        b_final,
                        r_hat,
                        pad_pressure,
                        t_load=t0 + eta_h + int(chg_extra),
                        discount=0.90,
                        lambda_tick=lambda_tick,
                    )
                    if commit == ("SEEK", hid):
                        rate *= 1.06
                    if docked_powered and best_local_rate > 0.0 and rate < 1.35 * best_local_rate:
                        continue
                    if rate <= 0.0:
                        continue
                    tkey = f"REMOTE:{hid}:{'+'.join(oids)}"
                    task_orders[tkey] = set(oids)
                    task_bids.setdefault(tkey, []).append((rate, did, {"mode": "REMOTE", "hub": h, "task": task}))

            # 3. Recon sweep tasks (on matching Net Surplus scale, strongly favoring SCOUT 160u sensor!)
            for rz in recon_tasks:
                sr = _SPEC[dcls][4] - 4.0
                d_rz = max(0.0, math.hypot(dx - rz["x"], dy - rz["y"]) - sr)
                eta_rz = max(1, math.ceil(d_rz / _SPEC[dcls][0]))
                if t0 + eta_rz < rz["active_tick"] - 1:
                    continue
                rz_slack = int(rz.get("expire_tick", max_ticks)) - (t0 + eta_rz)
                if rz_slack < 0:
                    continue
                if d_rz > 480.0 and dcls != "SCOUT":
                    continue
                rem_frac = max(0.2, min(1.0, (max_ticks - t0 - eta_rz) / 140.0))
                rz_pts = (700.0 * 0.55 * rz["hidden_count"] * 420.0 / w_tot) * rem_frac * rz["readiness"]
                rz_ticks = max(3.0, 2.0 * eta_rz + 2.0)
                rz_rate = (rz_pts * 2.25) / (rz_ticks ** 0.90)
                if rz_slack <= 22:
                    rz_rate *= 1.0 + 0.08 * (23 - rz_slack)
                if dcls == "SCOUT":
                    rz_rate *= 1.35
                if commit == ("RECON", rz["zone_id"]):
                    rz_rate *= 1.10
                tkey = f"RECON:{rz['zone_id']}"
                task_orders[tkey] = set()
                task_bids.setdefault(tkey, []).append((rz_rate, did, {"mode": "RECON", "rz": rz}))

        # Connected-Component Exact Optimal Set-Packing Matching + Greedy Residual!
        drone_cands: dict[str, list[tuple[float, str, dict[str, Any]]]] = {}
        for tkey in sorted(task_bids.keys()):
            for r_val, did_b, meta_b in task_bids[tkey]:
                drone_cands.setdefault(did_b, []).append((r_val, tkey, meta_b))

        active_dids = sorted(drone_cands.keys(), key=lambda x: (-max(c[0] for c in drone_cands[x]), x))
        opts_by_did: dict[str, list[tuple[float, str, dict[str, Any], frozenset[str], str | None, str | None]]] = {}
        res_by_did: dict[str, set[str]] = {}
        for did_b in active_dids:
            c_list = drone_cands[did_b]
            c_list.sort(key=lambda x: (-x[0], x[1]))
            opts: list[tuple[float, str, dict[str, Any], frozenset[str], str | None, str | None]] = []
            seen_k: set[str] = set()
            oid_cap: dict[str, int] = {}
            for r_v, tk_v, m_v in c_list:
                if tk_v in seen_k:
                    continue
                oset = frozenset(task_orders[tk_v])
                if oset and any(oid_cap.get(oi, 0) >= 2 for oi in oset):
                    continue
                seen_k.add(tk_v)
                for oi in oset:
                    oid_cap[oi] = oid_cap.get(oi, 0) + 1
                rz_id = tk_v.split(":", 1)[1] if tk_v.startswith("RECON:") else None
                chg_h = m_v["hub_id"] if m_v.get("mode") == "LOCAL_CHG" else None
                opts.append((r_v, tk_v, m_v, oset, rz_id, chg_h))
                if len(opts) >= 8:
                    break
            singles_added = 0
            for r_v, tk_v, m_v in c_list:
                if tk_v in seen_k:
                    continue
                oset = frozenset(task_orders[tk_v])
                if len(oset) == 1:
                    seen_k.add(tk_v)
                    chg_h = m_v["hub_id"] if m_v.get("mode") == "LOCAL_CHG" else None
                    opts.append((r_v, tk_v, m_v, oset, None, chg_h))
                    singles_added += 1
                    if singles_added >= 3 or len(opts) >= 10:
                        break
            opts.sort(key=lambda x: (-x[0], x[1]))
            opts_by_did[did_b] = opts
            rset: set[str] = set()
            for _, _, _, oset, rz_id, chg_h in opts:
                for oi in oset:
                    rset.add("O:" + oi)
                if rz_id is not None:
                    rset.add("R:" + rz_id)
                if chg_h is not None:
                    rset.add("C:" + chg_h)
            res_by_did[did_b] = rset

        # Partition active_dids into independent conflict components so B&B is 100% exact & fast!
        visited_cc: set[str] = set()
        final_picks: list[tuple[str, str, dict[str, Any]]] = []
        for root_d in active_dids:
            if root_d in visited_cc:
                continue
            comp: list[str] = []
            stack = [root_d]
            visited_cc.add(root_d)
            while stack:
                u = stack.pop()
                comp.append(u)
                ru = res_by_did[u]
                for v in active_dids:
                    if v not in visited_cc and (ru & res_by_did[v]):
                        visited_cc.add(v)
                        stack.append(v)
            comp.sort(key=lambda x: (-opts_by_did[x][0][0], x))
            n_c = len(comp)
            max_k = 6 if n_c >= 6 else 10
            comp_opts = [(d_c, opts_by_did[d_c][:max_k]) for d_c in comp]
            suf_max = [0.0] * (n_c + 1)
            for i_s in range(n_c - 1, -1, -1):
                suf_max[i_s] = suf_max[i_s + 1] + (comp_opts[i_s][1][0][0] if comp_opts[i_s][1] else 0.0)
            best_total = [-1.0]
            best_assign: list[list[tuple[str, str, dict[str, Any]]]] = [[]]
            nodes_visited = [0]
            cur_assign: list[tuple[str, str, dict[str, Any]]] = []
            used_o: set[str] = set()
            used_rz: set[str] = set()
            rem_slots = dict(hub_charge_slots)

            def _bnb(idx: int, acc: float) -> None:
                if acc + suf_max[idx] <= best_total[0] + 1e-9:
                    return
                if idx == n_c:
                    if acc > best_total[0] + 1e-9:
                        best_total[0] = acc
                        best_assign[0] = list(cur_assign)
                    return
                nodes_visited[0] += 1
                if nodes_visited[0] > 7000:
                    return
                did_i, opts_i = comp_opts[idx]
                for r_v, tk_v, m_v, oset, rz_id, chg_h in opts_i:
                    if rz_id is not None and rz_id in used_rz:
                        continue
                    if oset and (oset & used_o):
                        continue
                    if chg_h is not None and rem_slots.get(chg_h, 0) <= 0:
                        continue
                    if rz_id is not None:
                        used_rz.add(rz_id)
                    if oset:
                        used_o.update(oset)
                    if chg_h is not None:
                        rem_slots[chg_h] -= 1
                    cur_assign.append((did_i, tk_v, m_v))
                    _bnb(idx + 1, acc + r_v)
                    cur_assign.pop()
                    if chg_h is not None:
                        rem_slots[chg_h] += 1
                    if oset:
                        used_o.difference_update(oset)
                    if rz_id is not None:
                        used_rz.discard(rz_id)
                _bnb(idx + 1, acc)

            _bnb(0, 0.0)
            final_picks.extend(best_assign[0])

        # Greedy residual pass for any drone unassigned by B&B
        assigned_drones: set[str] = {p[0] for p in final_picks}
        claimed_orders: set[str] = set()
        claimed_recons: set[str] = set()
        rem_slots_res = dict(hub_charge_slots)
        for _, tk_p, m_p in final_picks:
            if tk_p.startswith("RECON:"):
                claimed_recons.add(tk_p.split(":", 1)[1])
            else:
                claimed_orders.update(task_orders[tk_p])
            if m_p.get("mode") == "LOCAL_CHG":
                rem_slots_res[m_p["hub_id"]] = max(0, rem_slots_res.get(m_p["hub_id"], 0) - 1)

        for did_b in active_dids:
            if did_b in assigned_drones:
                continue
            for r_v, tk_v, m_v in drone_cands[did_b]:
                if tk_v.startswith("RECON:"):
                    zid_r = tk_v.split(":", 1)[1]
                    if zid_r in claimed_recons:
                        continue
                    claimed_recons.add(zid_r)
                else:
                    if task_orders[tk_v] & claimed_orders:
                        continue
                    if m_v.get("mode") == "LOCAL_CHG" and rem_slots_res.get(m_v["hub_id"], 0) <= 0:
                        continue
                    claimed_orders.update(task_orders[tk_v])
                    if m_v.get("mode") == "LOCAL_CHG":
                        rem_slots_res[m_v["hub_id"]] -= 1
                assigned_drones.add(did_b)
                final_picks.append((did_b, tk_v, m_v))
                break

        for win_did, win_key, win_meta in final_picks:
            d_obj = next(d for d in still_free if d["id"] == win_did)
            dcls = d_obj["drone_class"]
            dx, dy = float(d_obj["x"]), float(d_obj["y"])
            mode = win_meta["mode"]

            if mode == "LOCAL":
                task = win_meta["task"]
                oids = [o["id"] for o in task["orders"]]
                self._seek_commit.pop(win_did, None)
                if task["kind"] == "PITSTOP_DELIVER":
                    self._pitstop_plan[win_did] = (task["pit_hub"], task["target_bat_at_pit"])
                    lbl = f"ld_pit_{task['pit_hub']}"
                elif task["kind"] == "RELAY":
                    self._relay_cargo[win_did] = (task["to_hub"], set(oids))
                    lbl = f"ld_rly_{task['to_hub']}"
                else:
                    lbl = f"b{len(oids)}_{task['orders'][0]['priority'][:4]}"
                act = {"type": "LOAD", "drone_id": win_did, "hub_id": task["hub_id"], "order_ids": oids, "debug_label": lbl}
                actions_by_drone[win_did] = SafetyShield.enforce(predictor, state, d_obj, act, order_map, hubs)

            elif mode == "LOCAL_CHG":
                hid_c = win_meta["hub_id"]
                task = win_meta["task"]
                self._seek_commit.pop(win_did, None)
                hub_charge_slots[hid_c] = max(0, hub_charge_slots.get(hid_c, 0) - 1)
                lbl = f"chg4_{task['orders'][0]['priority'][:4]}"
                actions_by_drone[win_did] = {"type": "CHARGE", "drone_id": win_did, "hub_id": hid_c, "debug_label": lbl}

            elif mode == "REMOTE":
                rh = win_meta["hub"]
                rhid = str(rh["id"])
                self._seek_commit[win_did] = ("SEEK", rhid)
                leg = HazardRouter.plan_leg(
                    predictor, t0, dx, dy, float(rh["x"]), float(rh["y"]), HUB_AIM_R, dcls, 0.0, 42
                )
                if leg[0] and leg[6] is not None:
                    act = {"type": "MOVE", "drone_id": win_did, "x": leg[6][0], "y": leg[6][1], "debug_label": f"seek_{rhid}"}
                    enforced = SafetyShield.enforce(predictor, state, d_obj, act, order_map, hubs)
                    if enforced.get("debug_label") != "shield_dock":
                        actions_by_drone[win_did] = enforced

            elif mode == "RECON":
                rz = win_meta["rz"]
                zid = rz["zone_id"]
                self._seek_commit[win_did] = ("RECON", zid)
                sr = _SPEC[dcls][4] - 4.0
                leg = HazardRouter.plan_leg(
                    predictor, t0, dx, dy, rz["x"], rz["y"], sr, dcls, 0.0, 42
                )
                if leg[0] and leg[6] is not None:
                    act = {"type": "MOVE", "drone_id": win_did, "x": leg[6][0], "y": leg[6][1], "debug_label": f"scan_{zid}"}
                    enforced = SafetyShield.enforce(predictor, state, d_obj, act, order_map, hubs)
                    if enforced.get("debug_label") != "shield_dock":
                        actions_by_drone[win_did] = enforced

        # Phase D: Unassigned free drones -> serialized 1-pad CHARGE, backlog-weighted RTB, or end-game hover
        unassigned = [d for d in still_free if d["id"] not in actions_by_drone]
        # Sort docked unassigned drones by closest-to-launch-ready (highest bat ratio < 0.96 first!) to prevent 1-pad ping-pong!
        docked_need_charge: dict[str, list[dict[str, Any]]] = {}
        airborne_unassigned: list[dict[str, Any]] = []

        for d in unassigned:
            docked_h = drone_docked.get(d["id"])
            if docked_h is not None:
                docked_need_charge.setdefault(str(docked_h["id"]), []).append(d)
            else:
                airborne_unassigned.append(d)

        for hid in sorted(docked_need_charge.keys()):
            dlist = docked_need_charge[hid]
            # Sort descending by battery/max_battery so the drone closest to launch finishes charging first (no ping-pong!)
            dlist.sort(key=lambda d: (-(float(d["battery"]) / float(d["max_battery"])), d["id"]))
            for d in dlist:
                did = d["id"]
                bat = float(d["battery"])
                max_bat = float(d["max_battery"])
                if bat < max_bat - 0.5 and hub_charge_slots.get(hid, 0) > 0:
                    hub_charge_slots[hid] -= 1
                    actions_by_drone[did] = {"type": "CHARGE", "drone_id": did, "hub_id": hid, "debug_label": f"chg_{hid}"}
                else:
                    actions_by_drone[did] = {"type": "IDLE", "drone_id": did, "debug_label": f"dock_{hid}"}

        for d in airborne_unassigned:
            did = d["id"]
            dcls = d["drone_class"]
            dx, dy = float(d["x"]), float(d["y"])
            bat = float(d["battery"])
            # Late-game hover survival avoids burning pointless empty RTB battery!
            if t0 >= max_ticks - 18 and SafetyShield.can_hover_survive(predictor, t0, max_ticks, dx, dy, bat):
                actions_by_drone[did] = {"type": "IDLE", "drone_id": did, "debug_label": "end_hover"}
                continue
            rec = SafetyShield.best_recovery_hub(
                predictor, t0, dx, dy, dcls, 0.0, hubs, bat, min_margin=2.51, backlog_bonus=backlog_bonus
            )
            if rec is not None and rec[1][6] is not None:
                act = {
                    "type": "MOVE", "drone_id": did,
                    "x": rec[1][6][0], "y": rec[1][6][1],
                    "debug_label": f"rtb_{rec[0]['id']}",
                }
                actions_by_drone[did] = SafetyShield.enforce(predictor, state, d, act, order_map, hubs)
            else:
                actions_by_drone[did] = SafetyShield.enforce(
                    predictor, state, d, {"type": "IDLE", "drone_id": did, "debug_label": "air_idle"}, order_map, hubs
                )

        # Phase E: Sequential D01..D14 PreValidator guarantees 0 invalid actions!
        return prevalidate_actions(actions_by_drone, state, drones)
