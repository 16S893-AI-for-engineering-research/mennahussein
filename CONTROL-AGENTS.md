# Orchestrator + MPC agents — first implementation

This is runnable **workflow and LLM-decision code**, not another chart. It implements two roles with separate prompts, a persistent human gate, bounded configuration selection and explicit tool calls. It does **not** itself implement or register the engine model, trajectory propagator, MPC optimizer or numerical verifier. The standalone MATLAB trajectory baseline is now under `src/agents/mpc_supervisor/tools/matlab/` with its tests and README. It still needs an explicit adapter and integration validation before this workflow can call it. It never substitutes the old mission-planner placeholder successes for those tools.

## What works now

- **Orchestrator:** validates a human-authored spec; optionally asks an LLM for a plan/risk review; saves the run; records exact-spec human approval; delegates once to the MPC agent; saves results for human accept/reject.
- **MPC agent:** asks an LLM to select an ID from the approved configuration menu, ask a concrete human question, or stop. It cannot supply new constraints or controls. The host executes the fixed tool chain and returns numerical feedback for the next bounded attempt.
- **Provider adapter:** standard-library client for an explicitly configured OpenAI-compatible Chat Completions endpoint that supports `response_format: json_object`. No model/provider default, dependency install or live API call was made during implementation.
- **Human gate:** approval is tied to a canonical SHA-256 hash of the whole spec, including configurations, limits, tool versions and attempt budget. Revisions require a **new draft and approval**. Acceptance of results is separate from approval to execute.
- **Trace:** prompts, model decisions, tool inputs/results/errors and human actions are saved in each run's `run.json`. Treat these files as potentially sensitive; use only public/synthetic inputs. The default `.agent-runs/` directory is gitignored.

## Directory and instruction ownership

```text
src/agents/                      # consolidated implementation tree
  control/                        # contracts, persistence, model adapter, tool boundary
    skills/shared.md              # universal instructions for these two application agents
  orchestrator/
    agent.py
    AGENTS.md                     # role boundaries and developer ownership
    skills/policy.md              # plan and handoff instructions
  mpc_supervisor/
    agent.py
    AGENTS.md                     # config-only role, no approval authority
    skills/policy.md              # exact decision schema and routing policy
    tools/
      engines/                    # simple-v1 engine_model (simple_engine.py)
      verification/               # simple-v1 verify (SciPy re-integration)
      vertical_model.py, registry.py  # simple-v1 shared model + registry
      doe/                        # existing DOE + sensitivity implementation
      mpc/                        # existing Python controller prototype
      simulations/                # existing Python vertical-flight prototype
      matlab/                     # standalone MATLAB planar baseline + README
        tests/                    # MATLAB numerical regression suite
scripts/control_agents.py         # human-facing CLI
examples/control_agents/draft_spec.json
```

See `src/agents/README.md` for the consolidated tree. Legacy `mission_planner/` remains a separate scaffold. The actual DOE implementation now lives under `mpc_supervisor/tools/doe/`; its historical SensitivityDOEAgent class name does not make it an LLM subagent. Old `src.engines`, `src.doe`, `src.mpc`, `src.simulations` and `src.agents.sensitivity_doe_agent` imports forward to the same canonical modules; their old directories contain no duplicate algorithms. Current examples use `src.agents.mpc_supervisor.tools.*`. Historical diagrams/build reports may retain older paths. Consolidation does not connect or validate scientific tools automatically.

`guidance.py` explicitly loads the shared skill + role AGENTS.md + role skills into each model request: orchestrator gets `control/skills/handoff.md` + its policy; MPC gets `mpc_supervisor/skills/routing.md` + its policy. These are application-level instructions, **not newly installed Pi skills/extensions**. Existing `.pi/skills/grill-me` and `grilling` remain unchanged. The orchestrator can use one model and MPC another via the Python API's `mpc_model` argument; the CLI uses the same configured model for both roles.

The orchestrator's state transitions are deterministic host code. Its LLM supplies planning advice, not approval authority. The MPC LLM supplies configuration choices, not numerical verification. Neither role is a separately running daemon or an autonomous flight controller.

## Try the local workflow (no network)

From `mennahussein/`:

```sh
.venv/bin/python scripts/control_agents.py create examples/control_agents/draft_spec.json
```

The output includes `run_id`, the full spec and `current_spec_hash`. **Review the spec**; the example is synthetic and its parameter values are illustrative, not engineering recommendations. Save the displayed ID/hash yourself:

```sh
.venv/bin/python scripts/control_agents.py show RUN_ID
.venv/bin/python scripts/control_agents.py approve RUN_ID \
  --spec-hash HASH_YOU_REVIEWED --by 'Your name' \
  --note 'Reviewed the synthetic assumptions, configurations, constraints and budget.'
.venv/bin/python scripts/control_agents.py run RUN_ID
```

The CLI registers the **simple-v1** tools (`src/agents/mpc_supervisor/tools/README.md`). `draft_spec.json` pins other versions, so its run returns **`blocked` (exit 2)** before any LLM call. Use `examples/control_agents/simple_v1_spec.json` for a runnable synthetic case; it needs a configured model for the MPC config choice. A run is single-use; to revise or execute after a blocked attempt, create and approve a new draft. `show` works across process restarts.

Exit codes: `0` for completed CLI operations (including a candidate awaiting review), `1` for invalid operations/configuration, `2` for an execution that is blocked or needs human intervention. Always inspect `status`; exit 0 is not a flight-success claim.

## Optional LLM planning

Set `LV_AGENT_API_URL` to your full Chat Completions endpoint, `LV_AGENT_MODEL` to your chosen model ID, and, if needed, `LV_AGENT_API_KEY` in your shell. Do not put credentials in the spec, command-line arguments or repo. Remote endpoints must use HTTPS; HTTP is allowed only for local servers. Redirects are disabled to avoid forwarding credentials elsewhere.

```sh
.venv/bin/python scripts/control_agents.py plan DRAFT_RUN_ID
```

This sends the spec and readiness report to the configured provider. It returns a concise summary and risks while leaving the run in `draft`. Planning is optional: you can review and approve a hand-authored spec without an LLM plan. Review any risks yourself; the model's advice does not resolve missing scientific assumptions. The adapter is tested using mocked transport; compatibility with your specific service/model still needs a live test you authorize/configure.

## Next phase: implement and register tools

Use the Python API once the physics tools exist:

```python
from src.agents.control.model import OpenAICompatibleModel
from src.agents.control.tools import Tool
from src.agents.orchestrator import Orchestrator

# Import these only from the real, tested tool modules once implemented.
# tools = {
#     'engine_model': Tool('v1', run_engine),
#     'mpc_solve': Tool('v1', solve_mpc),
#     'trajectory_model': Tool('v1', propagate),
#     'verify': Tool('v1', verify_numerically),
# }
# agent = Orchestrator('.agent-runs', model=OpenAICompatibleModel.from_env(), tools=tools)
```

The registry is supplied by trusted application code. There is no model-controlled module loading, shell execution, approval function or arbitrary tool selection. Version labels must match `spec.tool_versions`. Labels are caller assertions, **not code-content attestations**; immutable builds/hashes are a later improvement.

| Tool | Input supplied by host | Required output boundary |
|---|---|---|
| `engine_model` | `spec`, `input` (approved engine-state values) | Nonempty JSON object describing available propulsion; exact physical schema is next-phase work |
| `mpc_solve` | `spec`, approved `config`, `propulsion` | JSON object with `status: solved` and a tool-defined numerical solution; other status values become failed-attempt feedback |
| `trajectory_model` | Solver input plus `solution` | Nonempty JSON object containing propagated evidence; adapter must reject absent controls, invalid units, empty trajectories etc. |
| `verify` | Previous input plus `trajectory` | `checks` object with **exactly all names** from `verification_checks`, each a boolean; optional evidence/notes |

All objects must be finite JSON. Each tool gets a deep copy so mutation cannot rewrite the approved spec or another tool's inputs. The host checks structural contracts, menu membership, declared versions and verifier coverage. **Only the future numerical verifier can establish constraint validity**; passing arbitrary booleans from a test double proves nothing physical.

Execution chain:

```text
engine_state -> engine_model -> available propulsion
thrust_profile ----------------> supplied propulsion input
                                      |
LLM selects approved config -> mpc_solve -> trajectory_model -> verify
               ^                                            |
               +--------- failed numerical checks ---------+
                           (total attempts <= max_attempts)
```

The trajectory dynamics used for prediction must be accessible to the MPC solver through its future adapter. This workflow evaluates a candidate; it is not yet a time-stepping receding-horizon flight loop. A known thrust profile bypasses engine inversion, but does not eliminate requirements for mass flow, units and other model inputs. Those physical contracts must be agreed before building the tools.

Every required numerical check must pass before status becomes `awaiting_review`. The human then calls:

```sh
.venv/bin/python scripts/control_agents.py review RUN_ID \
  --decision accept --by 'Your name' --note 'Reviewed numerical evidence and limitations.'
```

Use `reject` to decline. No database publication, git push or PR merge occurs. Failed/blocked runs cannot be accepted via this command; preserve them as evidence and create a new approved run after addressing the issue.

## State and enforcement limits

```text
draft -> approved -> running -> awaiting_review -> accepted / rejected
                         |----> blocked
                         |----> awaiting_human
```

- Invalid model output, invented config IDs, explicit human questions, tool exceptions and incomplete verifier reports stop for human intervention. Numerical failures may use the remaining attempts; the total number of model decisions is capped by `max_attempts` (1–20).
- Each provider request has a socket timeout (60 seconds by default); no automatic provider retries. **A strict end-to-end deadline is not implemented.** In-process trusted tool calls cannot be forcibly terminated by this version; future subprocess adapters need enforced solver/simulation timeouts.
- Per-run writer locks and atomic JSON replacement prevent ordinary concurrent updates. A hard crash leaves a stale lock / `running` state; inspect it rather than automatically replaying a possibly completed tool call. Create a fresh run after investigation.
- Approval is a **local human attestation**, not authenticated identity. Anyone who can edit the run files or invoke the Python methods can bypass it. AGENTS.md and skills are guidance, not security. This version does not install a sandbox. Before untrusted/multi-user deployment, enforce human authorization and filesystem/network/tool permissions outside the model.
- Specs do not yet validate physical dimensions, flight feasibility or controller safety. Accepted means the user accepted a recorded candidate, not a flightworthiness certification.

## Tests

```sh
.venv/bin/python -m unittest discover -s tests -p 'test_control*.py' -v
```

Test doubles are defined **only in tests**. They exercise actual agent state/dispatch logic, not the physics. The existing full suite currently cannot import `test_figure.py` in this venv because SciPy is absent; no packages were installed or old scientific code modified as part of this implementation.
