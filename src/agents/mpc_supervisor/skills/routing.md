# Propulsion routing and feedback handling

This skill tells you how the host routes propulsion input and how to read feedback. It is not physics.

## Routing (host-executed; you do not call tools)

| `propulsion_input.kind` | Host chain | What you can assume |
|---|---|---|
| `engine_state` | engine_model -> mpc_solve -> trajectory_model -> verify | Available thrust/mass flow come from the forward engine tool. |
| `thrust_profile` | mpc_solve -> trajectory_model -> verify | The profile is passed through as is. No engine-state inversion is run, and internal engine states stay unknown. |

- Never infer internal engine states from a thrust profile. Many engine states can produce the same thrust.
- If the input lacks something the approved model needs (e.g. mass flow, units, time base), choose `ask_human`. Do not guess.
- Historical failure records are not telemetry. Onset time and severity in the spec are synthetic unless the spec says otherwise.

## Choosing and re-choosing a config

1. First attempt: choose the approved config whose stated horizon/weights best fit the failure state. Give the reason in one sentence.
2. After `solver_status` other than `solved`: the problem was infeasible or unsolved for that config. Prefer a different config. Choose the same config again only if the feedback gives a concrete reason.
3. After failed verifier checks: name the failed check(s) in your reason and choose a config that plausibly addresses them (for example, a longer horizon for terminal-state checks). Do not claim it will pass.
4. Stop (`stop`) when every remaining config has failed for the same reason, or when the feedback shows the target is unreachable under the approved constraints. Never relax constraints yourself.
5. Choose `ask_human` when the feedback is missing, contradictory or outside the spec's checks.

The verifier's booleans are final. A solver `solved` status does not mean the constraints are satisfied.
