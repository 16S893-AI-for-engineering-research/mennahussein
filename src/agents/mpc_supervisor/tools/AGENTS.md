# MPC-owned tools

Follow repository and parent-agent instructions. This directory is the canonical
home for engine, DOE, Python controller/simulation and MATLAB numerical work.

- Implement scientific code only in its relevant package here; old src-level
  packages and the old sensitivity_doe_agent path are compatibility forwarders.
- Preserve numerical equations, units and behavior during path-only changes.
- `doe/` contains existing numerical code, not an LLM subagent despite its old
  SensitivityDOEAgent class name. `engines/simple_engine.py` is the simple-v1 engine; see README.md for all simple-v1 tools.
- `matlab/` is a planar open-loop baseline; do not label it a closed-loop MPC
  controller. Its regression tests live with the model.
- Tools are not automatically registered. Integrate via the explicit contract in
  `src/agents/control/tools.py`, with versioning, tests and human approval.
- Do not bypass approval, silently change limits, or return placeholder success.
- Importing the MPC agent must not eagerly load scientific dependencies or start
  MATLAB. Optional scientific imports belong at explicit tool-use boundaries.

See `../../README.md` (agent-tree guide) and individual tool READMEs for scope.
