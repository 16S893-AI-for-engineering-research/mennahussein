"""simple-v1 receding-horizon MPC: throttle search over a short horizon.

At each step k the controller measures the state and the CURRENT available
thrust only (no foreknowledge of the failure), predicts with that thrust held
constant over the horizon, and picks the constant throttle minimising

    J = sum_i  w_track*((h_i-h*)/h_tol)^2 + w_vel*((v_i-v*)/v_tol)^2 + w_effort*u^2
        + 1e6 * (predicted hard-constraint violations)

over a two-stage grid (coarse then fine). The first step is applied to the
plant (the true capability, including any failure step) and the loop repeats.
Status is "infeasible" if any applied step's best prediction violated a hard
constraint; otherwise "solved". "solved" does not mean the target is reached.
"""
from ..vertical_model import VERSION, Capability, capability, parse_spec, propagate, rk4_step

PENALTY = 1e6


def _cost(plan, u, p, w, n_pred):
    tg, lim = p["target"], p["limits"]
    j = 0.0
    viol = 0
    for h, v, m in plan["x"][1:]:
        j += w.get("tracking", 0) * ((h - tg["h"]) / tg["h_tol"]) ** 2
        j += w.get("velocity", 0) * ((v - tg["v"]) / tg["v_tol"]) ** 2
        if h < lim["h_min"]:
            viol += 1
    j += w.get("effort", 0) * u * u * n_pred
    if plan["event"]:
        viol += 1
    return j + PENALTY * viol, viol


def _accel_ok(x, u, f_now, p):
    return u * f_now / x[2] <= p["limits"]["a_max"] + 1e-9


def mpc_solve(payload):
    spec, config = payload["spec"], payload["config"]
    p = parse_spec(spec)
    plant = capability(payload["propulsion"])
    lim, mdl = p["limits"], p["model"]
    horizon, w = config["horizon_steps"], config["weights"]
    x, t = list(p["x0"]), 0.0
    throttle, infeasible_steps, total = [], [], 0.0
    for k in range(mdl["steps"]):
        f_now = plant.thrust(t)
        pred = Capability([0.0], [f_now], plant.isp, linear=False)
        n_pred = min(horizon, mdl["steps"] - k)

        def score(u):
            if not _accel_ok(x, u, f_now, p):
                return PENALTY * 10 + u, 1
            return _cost(propagate(x, t, [u] * n_pred, pred, p), u, p, w, n_pred)

        lo, hi = lim["u_min"], lim["u_max"]
        grid = [lo + (hi - lo) * i / 10 for i in range(11)]
        best = min(grid, key=lambda u: score(u)[0])
        step = (hi - lo) / 10
        fine = [min(hi, max(lo, best + step * (i - 5) / 5)) for i in range(11)]
        best = min(fine + [best], key=lambda u: score(u)[0])
        j, viol = score(best)
        total += j
        if viol:
            infeasible_steps.append(k)
        throttle.append(best)
        # Apply to the plant: true capability, split at failure breakpoints.
        for _ in range(mdl["substeps"]):
            t_end = t + mdl["dt_s"] / mdl["substeps"]
            cuts = [b for b in plant.kinks() if t < b < t_end - 1e-12]
            for a, b in zip([t, *cuts], [*cuts, t_end]):
                x = rk4_step(a, x, best, b - a, plant, p)
            t = t_end
    return {"status": "infeasible" if infeasible_steps else "solved", "version": VERSION,
            "config_id": config["id"], "throttle": throttle, "cost": total,
            "infeasible_steps": infeasible_steps[:50],
            "predicted_final_state": {"altitude_m": x[0], "vertical_velocity_m_s": x[1], "mass_kg": x[2]},
            "assumption": "Prediction holds current measured thrust constant over the horizon"}
