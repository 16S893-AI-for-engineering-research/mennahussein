"""simple-v1 numerical verifier. Independent of the solver and trajectory code.

It re-reads the spec, recomputes thrust from the propulsion object and checks
the submitted trajectory. dynamics_consistency re-integrates the model with
SciPy's adaptive RK45 (solve_ivp), independently of the RK4 implementation.
Booleans here are the run's verdict; the LLM cannot override them.
"""
import bisect
import math

SUPPORTED = ("finite_trajectory", "actuator_limits", "state_constraints",
             "target_reached", "dynamics_consistency")
G0 = 9.80665
EPS = 1e-6


def _thrust_fn(propulsion):
    if propulsion.get("kind") == "engine_capability":
        segs = propulsion["segments"]
        ts, fs = [s["t_start_s"] for s in segs], [s["max_thrust_N"] for s in segs]
        isp = segs[0]["isp_s"]

        def f(t):
            return fs[max(bisect.bisect_right(ts, t) - 1, 0)]
        f.step = True
        return f, isp, ts
    if propulsion.get("kind") == "thrust_profile":
        v = propulsion["values"]
        ts, fs = v["time_s"], v["thrust_N"]

        def f(t):
            if t <= ts[0]:
                return fs[0]
            if t >= ts[-1]:
                return fs[-1]
            i = bisect.bisect_right(ts, t) - 1
            return fs[i] + (t - ts[i]) / (ts[i + 1] - ts[i]) * (fs[i + 1] - fs[i])
        return f, v["isp_s"], list(ts)
    raise ValueError("verify: unknown propulsion kind")


def _finite(xs):
    return all(isinstance(x, (int, float)) and math.isfinite(x) for x in xs)


def verify(payload):
    spec, traj = payload["spec"], payload["trajectory"]
    wanted = spec["verification_checks"]
    unknown = [c for c in wanted if c not in SUPPORTED]
    if unknown:
        raise ValueError("verify simple-v1 cannot evaluate: " + ", ".join(unknown))
    m, c, tg = spec["model"], spec["hard_constraints"], spec["target"]
    steps = int(round(m["t_final_s"] / m["dt_s"]))
    t, h, v, mass = (traj.get(k) for k in ("t_s", "altitude_m", "vertical_velocity_m_s", "mass_kg"))
    u = payload["solution"].get("throttle")
    thrust, isp, kinks = _thrust_fn(payload["propulsion"])
    ev, checks = {}, {}

    lists_ok = all(isinstance(a, list) for a in (t, h, v, mass, u))
    n = len(t) if lists_ok else 0
    finite = (lists_ok and n >= 2 and len(h) == len(v) == len(mass) == n and
              _finite(t) and _finite(h) and _finite(v) and _finite(mass) and
              all(b > a for a, b in zip(t, t[1:])))
    checks["finite_trajectory"] = bool(finite)
    complete = finite and n == steps + 1 and abs(t[-1] - m["t_final_s"]) < 1e-6
    ev["complete"] = bool(complete)

    act = lists_ok and len(u) == steps and _finite(u) and all(
        c["throttle_min"] - 1e-9 <= x <= c["throttle_max"] + 1e-9 for x in u)
    checks["actuator_limits"] = bool(act)

    if finite and act:
        accel = []
        for k in range(n - 1):  # recompute sensed accel at each node from the spec
            f = u[k] * thrust(t[k]) if mass[k] > c["dry_mass_kg"] else 0.0
            rho = m["rho0_kg_m3"] * math.exp(-max(h[k], 0) / m["scale_height_m"])
            drag = 0.5 * rho * m["cd_a_m2"] * v[k] * abs(v[k])
            accel.append((f - drag) / mass[k])
        ev["max_sensed_accel_m_s2"] = max(accel, default=0.0)
        ev["min_altitude_m"] = min(h)
        ev["min_mass_kg"] = min(mass)
        state_ok = (complete and min(h) >= c["min_altitude_m"] - EPS and
                    min(mass) >= c["dry_mass_kg"] - EPS and
                    max(accel, default=0) <= c["max_accel_m_s2"] + EPS)
        dh, dv = h[-1] - tg["altitude_m"], v[-1] - tg["vertical_velocity_m_s"]
        ev["final_altitude_error_m"], ev["final_velocity_error_m_s"] = dh, dv
        target_ok = complete and abs(dh) <= tg["altitude_tol_m"] and abs(dv) <= tg["velocity_tol_m_s"]
    else:
        state_ok = target_ok = False
    checks["state_constraints"] = bool(state_ok)
    checks["target_reached"] = bool(target_ok)

    if "dynamics_consistency" in wanted:
        checks["dynamics_consistency"], ev["dynamics"] = (
            _dynamics(spec, u, t, h, v, mass, thrust, isp, kinks) if finite and act
            else (False, "skipped: trajectory or throttle invalid"))
    return {"checks": {k: checks[k] for k in wanted}, "evidence": ev, "version": "simple-v1"}


def _dynamics(spec, u, t, h, v, mass, thrust, isp, kinks):
    from scipy.integrate import solve_ivp  # explicit tool-use boundary
    m, c = spec["model"], spec["hard_constraints"]

    def rhs(tt, x, uk, seg_t):
        hh, vv, mm = x
        f = uk * thrust(tt if seg_t is None else seg_t) if mm > c["dry_mass_kg"] else 0.0
        rho = m["rho0_kg_m3"] * math.exp(-max(hh, 0) / m["scale_height_m"])
        drag = 0.5 * rho * m["cd_a_m2"] * vv * abs(vv)
        return [vv, (f - drag) / mm - m["g_m_s2"], -f / (isp * G0)]

    x = [h[0], v[0], mass[0]]
    worst = {"altitude_m": 0.0, "vertical_velocity_m_s": 0.0, "mass_kg": 0.0}
    for k in range(len(t) - 1):
        a, b = t[k], t[k + 1]
        for lo, hi in zip([a, *[q for q in kinks if a < q < b]], [*[q for q in kinks if a < q < b], b]):
            seg_t = (lo + hi) / 2 if getattr(thrust, "step", False) else None
            sol = solve_ivp(rhs, (lo, hi), x, args=(u[k], seg_t), method="RK45", rtol=1e-9, atol=1e-6)
            if not sol.success:
                return False, f"solve_ivp failed: {sol.message}"
            x = [float(q) for q in sol.y[:, -1]]
            x[2] = max(x[2], c["dry_mass_kg"])
        for key, ref, val in zip(worst, x, (h[k + 1], v[k + 1], mass[k + 1])):
            worst[key] = max(worst[key], abs(ref - val))
    tol = {"altitude_m": 1.0 + 1e-4 * max(map(abs, h)),
           "vertical_velocity_m_s": 0.1 + 1e-4 * max(map(abs, v)),
           "mass_kg": 1e-3 + 1e-5 * mass[0]}
    ok = all(worst[k] <= tol[k] for k in worst)
    return ok, {"max_abs_error": worst, "tolerance": tol, "integrator": "scipy RK45 rtol=1e-9"}
