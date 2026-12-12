# MATLAB trajectory baseline

`three_dof_traj_model.m` is the cleaned-up standalone MATLAB version of
`Traj Model/ThreeDOF_trajProfile.m`. The original source is unchanged.
Only base MATLAB is needed. Tested with MATLAB R2026b.

Despite the inherited **3-DOF** name, this source models a **planar point mass**
with four states, not three independent spatial translations or attitude dynamics.
It is an open-loop baseline for future MPC work, **not an MPC controller**, and
is **not registered with the Orchestrator/MPC agent physics tools**. The existing
Python prototype `../mpc/simple_mpc.py` is separate and numerically unchanged.
The MATLAB sources and tests are
consolidated here under the MPC agent's `tools/matlab/` directory; moving them
does not register a callable adapter with the agent.

## Run

**To use MATLAB's Run button:** open
`src/agents/mpc_supervisor/tools/matlab/run_three_dof_sim.m` and press
**Run**. This script sets up the vertical-ascent sanity case, calls the model,
plots the results, and leaves `results` and `p` in your workspace. Edit the
settings in the script to change the run; the model itself remains a function.

Alternatively, from the `mennahussein/` project directory in MATLAB:

```matlab
addpath('src/agents/mpc_supervisor/tools/matlab');
r = three_dof_traj_model(false); % original inputs, no figures
fprintf('%s at %.6f s\n', r.status, r.t(end));

% A vertical-ascent sanity case (not a mission/reference trajectory):
p = three_dof_default_params();
p.sim.x0(4) = 90;
p.sim.t_final = 600;             % extends past second-stage burnout
r = three_dof_traj_model(true, p);

% Regression suite:
tests = runtests('src/agents/mpc_supervisor/tools/matlab/tests');
assertSuccess(tests);
```

The default call `three_dof_traj_model()` still plots. To customize, edit the
**full** struct from `three_dof_default_params`; partial structs, extra/misspelled
fields, nonfinite values and invalid initial conditions are rejected. Changing
Earth radius also requires updating the absolute radius in `p.sim.x0`.

**Important:** the original initial state is nearly stationary (`0.001 m/s`) at
`gamma = 89 deg`, with velocity-aligned thrust and no launch guidance. Once the
angle-rate unit bug is corrected, this case turns downward almost immediately
and returns `ground_impact` at approximately **0.0025 s**. It is deliberately not
made to appear successful by retaining the bug or silently adding steering.
A physically specified launch/pitch program is needed before using this as an
ascent reference. The vertical example checks propagation and staging only;
it does not demonstrate an orbital insertion or a validated Falcon 9 flight.

## Files and interface

| File | Purpose |
|---|---|
| `run_three_dof_sim.m` | Click-to-run script for the vertical-ascent sanity case |
| `three_dof_default_params.m` | Vehicle, environment, initial state and solver settings |
| `three_dof_propulsion.m` | Full-thrust burn schedule and mass accounting |
| `three_dof_dynamics.m` | Reusable continuous-time RHS and instantaneous telemetry |
| `three_dof_traj_model.m` | Input validation, segmented `ode45`, termination, results and plots |
| `tests/test_three_dof_traj_model.m` | 12 MATLAB regression tests |

```matlab
[dxdt, telemetry] = three_dof_dynamics(t, x, p);
[thrust, mass, phase, events] = three_dof_propulsion(t, p);
```

The low-level functions assume a valid full parameter struct; validation happens
in the simulator. Their optional `phase` argument is for keeping a single phase
fixed within an ODE segment, not for overriding the mission schedule. No throttle,
failure, restart, or optimized-control input is currently accepted. Mass flow is
nominal `thrust/(g0*Isp)`; varying thrust would require integrated propellant state
and revised staging logic, not simply scaling the acceleration term.

### Coordinates and equations

`x = [r; theta; v; gamma]` uses meters, degrees, m/s, degrees. Gamma is measured
from the local horizontal. With `g = mu/r^2`, `D = Cd*A*rho*v^2/2`:

```text
r_dot     = v sin(gamma)
theta_dot = (180/pi) v cos(gamma)/r
v_dot     = (T-D)/m - g sin(gamma)
gamma_dot = (180/pi) (v/r - g/v) cos(gamma)
```

Trigonometric evaluations use degrees. The original gamma equation omitted the
`180/pi` conversion; corrected outputs therefore **do not match the old curve**.
Assumptions: nonrotating spherical Earth, exponential atmosphere, constant Cd,
constant stage thrust/Isp, no lift or guidance. Below-ground trial evaluations
use sea-level density; accepted propagation stops at downward ground crossing.

### Staging

- Phase 1: first-stage burn.
- Phase 2: interstage coast. Stage 1 dry mass is dropped **at MECO**, preserving
  the original mass-model assumption, not the original plot's separation label.
- Phase 3: second-stage burn after `stage_sep_delay` seconds.
- Phase 4: coast with payload plus second-stage dry mass.

With default parameters: MECO/separation **147.6828 s**, ignition **159.6828 s**,
SECO **533.6551 s**. The default 510 s horizon ends before SECO.

Integration restarts at each boundary with continuous kinematic state and the
appropriate discontinuous thrust/mass. Mass depletion does not depend on the
instantaneous cutoff thrust. Each boundary is returned once, with **post-event**
telemetry. No adaptive integration step straddles a staging discontinuity.

### Results

- `t`: adaptive sample times [s], strictly increasing.
- `x`: N-by-4 state history in the units above.
- `altitude`: radial height [m]; `downrange`: surface arc relative to initial theta [m].
- `speed_rate`: instantaneous `dv/dt` [m/s²], N samples.
- `acceleration`: interval-average `diff(v)./diff(t)` [m/s²], N-1 samples, at
  `acceleration_time` (interval midpoints). Neither field is a 3-axis accelerometer.
- `thrust` [N], `mass` [kg], `phase` [1–4], `density` [kg/m³],
  `dynamic_pressure` [Pa], `drag` [N]: N samples each.
- `max_q.value` [Pa], `max_q.time` [s]: **sampled** maximum over the returned run,
  not a hard-coded flight event or a continuous maximum search.
- `events`: scheduled stage times, even if the run terminates before them.
- `params`: validated inputs used for the run.
- `status`: `completed`, `ground_impact`, or `low_speed`. Numerical solver failure
  raises an error rather than claiming completion.

The polar equations are singular at zero speed. Initial speed must exceed
`sim.min_speed`; a downward crossing stops propagation as `low_speed`. A speed
floor protects intermediate solver evaluations only. `completed` means the
requested simulation end time was reached, **not mission success**.

## Validation and remaining work

The 12 tests cover angle rates/forces, mass flow, exact staging boundaries,
full vertical propagation through burnout, original-state ground impact,
low-speed termination, zero interstage delay, a horizon ending exactly at MECO,
vacuum-coast energy/angular-momentum conservation, step refinement, invalid
inputs, and headless plot creation. All passed in MATLAB R2026b; Code Analyzer
reported no findings for the four model files.

Before live MPC integration: specify launch guidance and physical control inputs,
add propellant-state dynamics for variable thrust, agree the adapter/units schema,
validate against an independent trajectory reference, and implement numerical
constraint verification. No flightworthiness or reference-flight agreement is
claimed by these numerical regression tests.
