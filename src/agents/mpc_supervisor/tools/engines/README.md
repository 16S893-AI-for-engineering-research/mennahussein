# Engine-model tools

Canonical home: `src/agents/mpc_supervisor/tools/engines/`.

Moved from `src/engines/`. `simple_engine.py` is the registered simple-v1 engine_model: step thrust loss at
a synthetic onset with constant Isp (see ../README.md). No thermochemistry. Future work should define engine-state and degradation inputs,
thrust/mass-flow capability outputs, units, validation and model-version rules.

The nominal MATLAB propulsion schedule is in `../matlab/three_dof_propulsion.m`.
It is part of the open-loop baseline, not a general engine-health model.

`src.engines` remains only as a compatibility alias. Add new implementations here.
