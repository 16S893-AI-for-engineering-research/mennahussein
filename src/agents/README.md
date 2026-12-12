# Consolidated agent tree

This is the single implementation tree for the research workflow. The work from
the orchestration, MPC, MATLAB trajectory, engine and DOE sessions is organized
by ownership, not by session.

```text
src/agents/
├── AGENTS.md
├── orchestrator/                  # scope, approvals, delegation, final review
│   ├── agent.py
│   ├── AGENTS.md
│   └── skills/policy.md
├── lv_failure_database/           # database role facade; separate DB repo retained
│   ├── agent.py                   # explicitly loaded guidance + curator factory
│   ├── curation.py                # bounded LLM draft curation from supplied evidence
│   ├── AGENTS.md
│   ├── skills/                    # evidence policy + failure taxonomy
│   └── tools/                     # external script wrappers; isolated draft builds
├── control/                       # shared infrastructure; not a separate agent
│   ├── contracts.py               # approved experiment schema
│   ├── model.py                   # optional JSON LLM adapter
│   ├── store.py                   # run state and approval trace
│   ├── tools.py                   # explicit tool binding contracts
│   └── skills/                    # shared.md, handoff.md, evidence_audit.md (reviewer, not loaded)
├── mpc_supervisor/
│   ├── agent.py                   # approved config selection, bounded attempts
│   ├── AGENTS.md
│   ├── skills/                    # policy.md + routing.md
│   └── tools/
│       ├── README.md              # simple-v1 registered tool chain
│       ├── vertical_model.py      # simple-v1 shared equations, RK4
│       ├── registry.py            # build_registry() for the CLI
│       ├── engines/               # simple_engine.py (engine_model)
│       ├── verification/          # verifier.py (verify, SciPy)
│       ├── doe/                   # existing numerical DOE + sensitivity code
│       ├── mpc/                   # legacy Python controller prototype
│       ├── simulations/           # legacy Python vertical-flight prototype
│       └── matlab/                # tested planar open-loop baseline
│           ├── run_three_dof_sim.m
│           ├── three_dof_default_params.m
│           ├── three_dof_dynamics.m
│           ├── three_dof_propulsion.m
│           ├── three_dof_traj_model.m
│           └── tests/
└── mission_planner/               # retained legacy scaffold, not a new LLM role
```

The old `src/engines`, `src/doe`, `src/mpc`, `src/simulations` and
`src/agents/sensitivity_doe_agent` locations contain **only compatibility
forwarders**. Their modules/classes resolve to the canonical tools above; they
are not additional implementations or peer agents. New code must use canonical
imports. Historical reports/diagrams are not rewritten to imply they used this
layout at the time.

## Status and responsibility

| Owner | Working code / state | Next integration boundary |
|---|---|---|
| Orchestrator | Persistent human approvals, planning advice and bounded delegation | Model service configuration and real tool registration |
| MPC agent | Approved-menu decisions and failure escalation | Numerical tool adapters |
| LV failure database | Bounded LLM curation from supplied excerpts, hash-bound human review, script wrappers; drafts isolated from the live DB | Retrieval tools; manual merge stays human |
| simple-v1 tools | Registered engine, vertical trajectory, receding-horizon MPC, verifier, LHS failure-case DOE | Planar/3-DOF plant, real optimizer, engine physics |
| DOE | Existing Python implementation (`SensitivityDOEAgent` is its historic name, not an LLM) | Scientific regression tests + approved experiment adapter; requires SciPy |
| Python MPC / simulation | Existing prototypes; not validated flight tools | Review assumptions and interfaces before reuse |
| MATLAB | Planar open-loop model + numerical regression tests | Physical control inputs, units and agent adapter; not an MPC solver |

Consolidation does not silently wire any tool into the execution registry or
change numerical algorithms. The LLM roles still cannot invoke arbitrary files,
change approved constraints or approve their own results. The shared `control/`
package remains outside the MPC-specific tools because roles share it.

The database role is a peer of MPC, not an MPC tool. Its separate sibling
`lv-failure-db/` repository remains the source of truth for scripts, data, site,
Git history and daily updates. See [`lv_failure_database/README.md`](lv_failure_database/README.md)
for draft-only build wrappers and manual human review boundaries. This addition
does not register database tools with the experiment orchestrator.

## Entry points

From the repository root:

```sh
.venv/bin/python scripts/control_agents.py --help
.venv/bin/python -m src.agents.lv_failure_database --help
.venv/bin/python -m unittest discover -s tests -p 'test_control*.py' -v
.venv/bin/python -m unittest discover -s tests -p 'test_lv_failure_database.py' -v
```

MATLAB:

```matlab
results = runtests('src/agents/mpc_supervisor/tools/matlab/tests');
assertSuccess(results);
```

See `../../CONTROL-AGENTS.md` for approval semantics and deployment limitations,
and each tool's README for its physical assumptions. Dependencies and model
validation must be addressed explicitly; existing filenames or class names are
not evidence of complete capabilities.
