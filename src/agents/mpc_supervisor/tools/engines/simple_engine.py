"""simple-v1 forward engine model: synthetic engine state -> available thrust.

Throttle-scaled model, no combustion physics:
    T_avail(t) = F_nom                         for t <  failure_onset_s
               = F_nom * residual_fraction     for t >= failure_onset_s
    Isp constant; mdot = u * T_avail / (Isp * g0) is applied by the trajectory model.
Chamber pressure, O/F and turbomachinery are not modelled.
"""
from ..vertical_model import G0, VERSION, parse_engine_state, parse_spec


def engine_model(payload):
    spec = payload["spec"]
    parse_spec(spec)
    e = parse_engine_state(payload["input"])
    segments = [{"t_start_s": 0.0, "max_thrust_N": e["thrust"], "isp_s": e["isp"]}]
    if e["onset"] > 0:
        segments.append({"t_start_s": e["onset"], "max_thrust_N": e["thrust"] * e["residual"],
                         "isp_s": e["isp"]})
    else:
        segments[0]["max_thrust_N"] = e["thrust"] * e["residual"]
    return {"kind": "engine_capability", "version": VERSION, "label": "synthetic",
            "segments": segments,
            "max_mass_flow_kg_s": [s["max_thrust_N"] / (s["isp_s"] * G0) for s in segments],
            "assumptions": "Step thrust loss at onset; constant Isp; no Pc/O-F model"}
