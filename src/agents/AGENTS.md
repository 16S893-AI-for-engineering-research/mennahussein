# Agent workspace — canonical location

All agent implementations live in `mennahussein/src/agents/`. Follow the
repository-root `../../AGENTS.md` Backlog workflow. See `README.md` here for the
consolidated tree and current implementation status.

- `orchestrator/`: experiment planning, human approval, delegation and review.
- `mpc_supervisor/`: approved configuration selection and bounded tool execution.
  Its `tools/` owns engines, DOE, Python MPC/simulations and the MATLAB baseline.
- `lv_failure_database/`: database role guidance, curation skills and wrappers for
  the separate sibling `lv-failure-db/` scripts. Builds use isolated drafts;
  canonical data/site and daily refresh remain in that repository. `curation.py`
  drafts classifications from supplied excerpts for hash-bound human review; no
  orchestrator dispatch, retrieval or automatic merge/publication.
- `control/`: shared contracts, provider adapter, run state and universal skills.
- `mission_planner/`: older scaffold; placeholder outputs are not evidence.
- `sensitivity_doe_agent/`: compatibility forwarder only. Its implementation is
  now `mpc_supervisor/tools/doe/`, not a peer LLM agent.

Use `src.agents.<role>` and `src.agents.mpc_supervisor.tools.<package>` imports.
Do not put new implementations in the compatibility-only `src/engines`,
`src/doe`, `src/mpc`, `src/simulations`, or old sensitivity agent directories.

Each LLM role has scoped AGENTS.md, role-specific skills and explicit tool
access. Shared workflow skills are in `control/skills/`; prompts load them
explicitly. Instructions are not a sandbox. Consolidation is not automatic tool
registration or physical validation; preserve approval boundaries and fail
closed when tool bindings are missing.

CLI: `../../scripts/control_agents.py`. Guide: `../../CONTROL-AGENTS.md`.
Tests, from repository root:

```sh
.venv/bin/python -m unittest discover -s tests -p 'test_control*.py' -v
.venv/bin/python -m unittest discover -s tests -p 'test_lv_*.py' -v
```

Skills: `control/skills/{shared,handoff}.md`, `mpc_supervisor/skills/{policy,routing}.md`,
`lv_failure_database/skills/*.md`. `control/skills/evidence_audit.md` is for the
future reviewer subagent and is not loaded by any prompt yet.
