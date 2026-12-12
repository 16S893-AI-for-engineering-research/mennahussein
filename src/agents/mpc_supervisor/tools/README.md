# simple-v1 tools

A deliberately simple, fully registered tool chain so the Orchestrator → MPC
workflow runs end to end. It is a teaching/testing model, **not** a validated
launch-vehicle ascent or engine model. Registered in `scripts/control_agents.py`
via `registry.build_registry()` with version `simple-v1`.

| Tool | File | What it does |
|---|---|---|
| `engine_model` | `engines/simple_engine.py` | Synthetic engine state → available thrust: nominal thrust until `failure_onset_s`, then `nominal × residual_thrust_fraction`. Constant Isp. No Pc/O-F model. |
| `trajectory_model` | `simulations/vertical_trajectory.py` | Vertical point mass (altitude, vertical velocity, mass), fixed-step RK4 with `substeps` per control step, exponential-atmosphere drag, constant g, flat Earth. |
| `mpc_solve` | `mpc/receding_horizon.py` | Receding horizon: at each step it measures the current thrust (no foreknowledge of the failure), predicts with it held constant, and grid-searches one constant throttle over `horizon_steps`. Weights: `tracking`, `velocity`, `effort`. `infeasible` if any step's best prediction violated a constraint. |
| `verify` | `verification/verifier.py` | Independent checks (below). Re-integrates the dynamics with SciPy `solve_ivp` (RK45, rtol 1e-9). |
| failure-case DOE | `doe/failure_cases.py`, `scripts/sample_failure_cases.py` | Filters lv-failure-db cases (curated subsystem/phase, GCAT event_type), draws synthetic onset/residual thrust by seeded Latin hypercube, writes `case_set.json` + one draft spec per sample. |

Shared equations, schema and RK4: `vertical_model.py`.

## Spec fields (simple-v1)

- `model`: `id: vertical-point-mass`, `version: simple-v1`, `dt_s`, `t_final_s` (whole number of steps), `g_m_s2`, `cd_a_m2`, `rho0_kg_m3`, `scale_height_m`, `substeps`.
- `initial_state`: `altitude_m`, `vertical_velocity_m_s`, `mass_kg`.
- `target`: `altitude_m`, `altitude_tol_m`, `vertical_velocity_m_s`, `velocity_tol_m_s` (final state).
- `hard_constraints`: `throttle_min`, `throttle_max`, `dry_mass_kg`, `max_accel_m_s2` (sensed, (T−D)/m), `min_altitude_m`.
- `propulsion_input`: `engine_state` with `label: synthetic`, `nominal_thrust_N`, `isp_s`, `failure_onset_s`, `residual_thrust_fraction`; or `thrust_profile` with `label`, `time_s`, `thrust_N` (piecewise linear), `isp_s`.

See `examples/control_agents/simple_v1_spec.json`.

## Verifier checks

| Check | Passes when |
|---|---|
| `finite_trajectory` | All states finite, equal lengths, time strictly increasing |
| `actuator_limits` | One throttle per step, all within `[throttle_min, throttle_max]` |
| `state_constraints` | Full horizon reached, altitude ≥ `min_altitude_m`, mass ≥ dry mass, sensed accel ≤ `max_accel_m_s2` (recomputed from the spec) |
| `target_reached` | Final altitude and velocity within tolerances |
| `dynamics_consistency` | SciPy re-integration matches the submitted trajectory (≈1 m + 1e-4·max\|h\|, 0.1 m/s + 1e-4·max\|v\|) |

Unknown check names raise an error, so specs cannot ask for something the verifier does not test.

## DOE usage

```sh
.venv/bin/python scripts/sample_failure_cases.py examples/doe/failure_sampler.json .agent-runs/doe/run1
# Review .agent-runs/doe/run1/case_set.json (Gate 1), then per spec:
.venv/bin/python scripts/control_agents.py create .agent-runs/doe/run1/specs/sample_001_<case>.json
```

The case set separates `observed` (GCAT), `curated` (with review_status) and `synthetic` (LHS) values.
Historical cases only motivate scenarios; the onset and residual thrust are not historical measurements.

## Known limits

- 1-D vertical only: no pitch, lift, staging, Earth curvature or throttle dynamics.
- Step thrust loss only; no gradual degradation or Isp change.
- The MPC is a single-throttle grid search, not an optimal-control solver; `solved` does not mean the target was reached.
- Tests (`tests/test_simple_tools.py`) check the code against the model's own closed-form cases (vacuum coast, rocket equation), not against flight data.
