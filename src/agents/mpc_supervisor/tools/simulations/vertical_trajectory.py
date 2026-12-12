"""simple-v1 trajectory model: propagate the planned throttle sequence.

Uses the true available thrust (including the failure step) and fixed-step RK4
from ``vertical_model``. The verifier re-propagates independently with SciPy.
"""
from ..vertical_model import VERSION, capability, derivative, parse_spec, propagate


def trajectory_model(payload):
    p = parse_spec(payload["spec"])
    cap = capability(payload["propulsion"])
    u = payload["solution"].get("throttle")
    if not isinstance(u, list) or len(u) != p["model"]["steps"]:
        raise ValueError(f"solution.throttle must list {p['model']['steps']} values")
    run = propagate(p["x0"], 0.0, u, cap, p, record=True)
    xs = run["x"]
    n = len(xs) - 1
    accel = []
    for k in range(n + 1):  # sensed acceleration (thrust - drag)/m at each node
        uk = u[min(k, n - 1)] if n else 0.0
        dx, _ = derivative(run["t"][k], xs[k], uk, cap, p)
        accel.append(dx[1] + p["model"]["g"])
    return {"version": VERSION, "event": run["event"], "t_s": run["t"],
            "altitude_m": [x[0] for x in xs], "vertical_velocity_m_s": [x[1] for x in xs],
            "mass_kg": [x[2] for x in xs], "throttle": u[:n],
            "available_thrust_N": [cap.thrust(t) for t in run["t"][:n]],
            "sensed_accel_m_s2": accel}
