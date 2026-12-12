"""Shared definitions for the simple-v1 vertical point-mass tools.

Model: 1-D vertical flight of a point mass over a flat, non-rotating Earth.
States: altitude h [m], vertical velocity v [m/s] (up positive), mass m [kg].
Control: throttle u in [throttle_min, throttle_max], held piecewise constant.

    T     = u * T_avail(t)                       (0 once m <= dry mass)
    mdot  = -T / (Isp(t) * g0)
    D     = 0.5 * rho0 * exp(-h / H) * CdA * v * |v|
    dv/dt = (T - D) / m - g
    dh/dt = v

This is a deliberately simple teaching model: no attitude, no lift, no
gravity variation, no throttle dynamics. It is not a launch-vehicle ascent model.
Pure Python (no NumPy) so the agent workflow imports stay light.
"""
from __future__ import annotations

import bisect
import math

VERSION = "simple-v1"
MODEL_ID = "vertical-point-mass"
G0 = 9.80665  # standard gravity for Isp conversion [m/s^2]

MODEL_KEYS = {"id", "version", "dt_s", "t_final_s", "g_m_s2", "cd_a_m2",
              "rho0_kg_m3", "scale_height_m", "substeps"}
STATE_KEYS = {"altitude_m", "vertical_velocity_m_s", "mass_kg"}
TARGET_KEYS = {"altitude_m", "altitude_tol_m", "vertical_velocity_m_s", "velocity_tol_m_s"}
LIMIT_KEYS = {"throttle_min", "throttle_max", "dry_mass_kg", "max_accel_m_s2", "min_altitude_m"}
ENGINE_KEYS = {"label", "nominal_thrust_N", "isp_s", "failure_onset_s", "residual_thrust_fraction"}
PROFILE_KEYS = {"label", "time_s", "thrust_N", "isp_s"}
WEIGHT_KEYS = {"tracking", "velocity", "effort"}


def _num(name, value, lo=-math.inf, hi=math.inf, *, strict_lo=False):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError(f"{name} must be a finite number")
    if value < lo or value > hi or (strict_lo and value <= lo):
        raise ValueError(f"{name}={value} outside allowed range")
    return float(value)


def _exact(name, obj, keys):
    if not isinstance(obj, dict) or set(obj) != keys:
        raise ValueError(f"{name} must have exactly: " + ", ".join(sorted(keys)))


def parse_spec(spec):
    """Validate the simple-v1 physical fields of an already workflow-valid spec."""
    m = spec["model"]
    _exact("model", m, MODEL_KEYS)
    if m["id"] != MODEL_ID or m["version"] != VERSION:
        raise ValueError(f"model must be {MODEL_ID} {VERSION}")
    dt = _num("model.dt_s", m["dt_s"], 0.01, 10)
    tf = _num("model.t_final_s", m["t_final_s"], 0, 3600, strict_lo=True)
    if abs(tf / dt - round(tf / dt)) > 1e-9:
        raise ValueError("t_final_s must be a whole number of dt_s steps")
    if type(m["substeps"]) is not int or not 1 <= m["substeps"] <= 100:
        raise ValueError("model.substeps must be an integer from 1 to 100")
    model = {"dt_s": dt, "t_final_s": tf, "steps": int(round(tf / dt)), "substeps": m["substeps"],
             "g": _num("g_m_s2", m["g_m_s2"], 0, 30, strict_lo=True),
             "cd_a": _num("cd_a_m2", m["cd_a_m2"], 0, 100),
             "rho0": _num("rho0_kg_m3", m["rho0_kg_m3"], 0, 2),
             "H": _num("scale_height_m", m["scale_height_m"], 0, 1e5, strict_lo=True)}

    _exact("initial_state", spec["initial_state"], STATE_KEYS)
    s = spec["initial_state"]
    x0 = (_num("initial altitude", s["altitude_m"], 0, 1e5),
          _num("initial velocity", s["vertical_velocity_m_s"], -1e4, 1e4),
          _num("initial mass", s["mass_kg"], 0, 1e7, strict_lo=True))

    _exact("target", spec["target"], TARGET_KEYS)
    t = spec["target"]
    target = {"h": _num("target altitude", t["altitude_m"], 0, 1e6),
              "h_tol": _num("altitude_tol_m", t["altitude_tol_m"], 0, 1e5, strict_lo=True),
              "v": _num("target velocity", t["vertical_velocity_m_s"], -1e4, 1e4),
              "v_tol": _num("velocity_tol_m_s", t["velocity_tol_m_s"], 0, 1e4, strict_lo=True)}

    _exact("hard_constraints", spec["hard_constraints"], LIMIT_KEYS)
    c = spec["hard_constraints"]
    limits = {"u_min": _num("throttle_min", c["throttle_min"], 0, 1),
              "u_max": _num("throttle_max", c["throttle_max"], 0, 1),
              "dry": _num("dry_mass_kg", c["dry_mass_kg"], 0, x0[2], strict_lo=True),
              "a_max": _num("max_accel_m_s2", c["max_accel_m_s2"], 0, 1e4, strict_lo=True),
              "h_min": _num("min_altitude_m", c["min_altitude_m"], -1e3, 1e5)}
    if limits["u_min"] > limits["u_max"]:
        raise ValueError("throttle_min exceeds throttle_max")
    for cfg in spec["approved_configs"]:
        if not set(cfg["weights"]) <= WEIGHT_KEYS:
            raise ValueError("simple-v1 config weights may only use: " + ", ".join(sorted(WEIGHT_KEYS)))
    return {"model": model, "x0": x0, "target": target, "limits": limits}


def parse_engine_state(values):
    _exact("engine_state values", values, ENGINE_KEYS)
    if values["label"] != "synthetic":
        raise ValueError("simple-v1 engine states must be labelled synthetic")
    return {"thrust": _num("nominal_thrust_N", values["nominal_thrust_N"], 0, 1e8, strict_lo=True),
            "isp": _num("isp_s", values["isp_s"], 50, 500),
            "onset": _num("failure_onset_s", values["failure_onset_s"], 0, 1e5),
            "residual": _num("residual_thrust_fraction", values["residual_thrust_fraction"], 0, 1)}


class Capability:
    """Available (full-throttle) thrust T_avail(t) and Isp(t)."""

    def __init__(self, breakpoints, thrust, isp, *, linear):
        self.t, self.f, self.isp, self.linear = list(breakpoints), list(thrust), float(isp), linear

    def thrust(self, t):
        if self.linear:
            if t <= self.t[0]:
                return self.f[0]
            if t >= self.t[-1]:
                return self.f[-1]
            i = bisect.bisect_right(self.t, t) - 1
            w = (t - self.t[i]) / (self.t[i + 1] - self.t[i])
            return self.f[i] + w * (self.f[i + 1] - self.f[i])
        i = bisect.bisect_right(self.t, t) - 1  # step: segment i holds from t[i]
        return self.f[max(i, 0)]

    def kinks(self):
        return list(self.t)


def capability(propulsion):
    """Build T_avail/Isp from engine_model output or a passed-through thrust profile."""
    if not isinstance(propulsion, dict):
        raise ValueError("propulsion must be an object")
    if propulsion.get("kind") == "engine_capability":
        if propulsion.get("version") != VERSION:
            raise ValueError("engine capability version mismatch")
        segs = propulsion["segments"]
        if not segs or segs[0]["t_start_s"] != 0:
            raise ValueError("capability segments must start at t=0")
        isps = {s["isp_s"] for s in segs}
        if len(isps) != 1:
            raise ValueError("simple-v1 supports one Isp")
        return Capability([s["t_start_s"] for s in segs], [s["max_thrust_N"] for s in segs],
                          isps.pop(), linear=False)
    if propulsion.get("kind") == "thrust_profile":
        v = propulsion.get("values")
        _exact("thrust_profile values", v, PROFILE_KEYS)
        ts, fs = v["time_s"], v["thrust_N"]
        if (not isinstance(ts, list) or not isinstance(fs, list) or len(ts) != len(fs) or len(ts) < 2):
            raise ValueError("thrust_profile needs equal-length time_s and thrust_N lists (>= 2 points)")
        ts = [_num("time_s", x, 0, 1e5) for x in ts]
        fs = [_num("thrust_N", x, 0, 1e8) for x in fs]
        if ts[0] != 0 or any(b <= a for a, b in zip(ts, ts[1:])):
            raise ValueError("time_s must start at 0 and strictly increase")
        return Capability(ts, fs, _num("isp_s", v["isp_s"], 50, 500), linear=True)
    raise ValueError("Unknown propulsion kind for simple-v1")


def derivative(t, x, u, cap, p):
    h, v, m = x
    thrust = u * cap.thrust(t) if m > p["limits"]["dry"] else 0.0
    mp = p["model"]
    drag = 0.5 * mp["rho0"] * math.exp(-max(h, 0.0) / mp["H"]) * mp["cd_a"] * v * abs(v)
    return (v, (thrust - drag) / m - mp["g"], -thrust / (cap.isp * G0)), thrust


class _Frozen:
    """Step capability held at the sub-interval's segment (avoids endpoint jumps)."""
    def __init__(self, cap, t_mid):
        self.value, self.isp = cap.thrust(t_mid), cap.isp

    def thrust(self, t):
        return self.value


def rk4_step(t, x, u, dt, cap, p):
    if not cap.linear:  # callers split intervals at breakpoints
        cap = _Frozen(cap, t + dt / 2)

    def f(tt, xx):
        return derivative(tt, xx, u, cap, p)[0]
    k1 = f(t, x)
    k2 = f(t + dt / 2, [a + dt / 2 * b for a, b in zip(x, k1)])
    k3 = f(t + dt / 2, [a + dt / 2 * b for a, b in zip(x, k2)])
    k4 = f(t + dt, [a + dt * b for a, b in zip(x, k3)])
    x = [a + dt / 6 * (b + 2 * c + 2 * d + e) for a, b, c, d, e in zip(x, k1, k2, k3, k4)]
    x[2] = max(x[2], p["limits"]["dry"])  # cannot burn below dry mass
    return x


def propagate(x0, t0, throttles, cap, p, *, record=False):
    """Hold each throttle for one dt_s. Stops early if altitude drops below h_min."""
    dt, n = p["model"]["dt_s"], p["model"]["substeps"]
    x, t = list(x0), t0
    out = {"t": [t], "x": [list(x)], "event": None}
    for u in throttles:
        for _ in range(n):
            # Split substeps at capability breakpoints so step changes are not smeared.
            t_end = t + dt / n
            cuts = [k for k in cap.kinks() if t < k < t_end - 1e-12]
            for a, b in zip([t, *cuts], [*cuts, t_end]):
                x = rk4_step(a, x, u, b - a, cap, p)
            t = t_end
        out["t"].append(t)
        out["x"].append(list(x))
        if x[0] < p["limits"]["h_min"]:
            out["event"] = "below_min_altitude"
            break
    return out
