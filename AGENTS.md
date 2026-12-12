
<!-- BACKLOG.MD GUIDELINES START -->
<!-- backlog.md-instructions-version: 1.55.3 -->
<CRITICAL_INSTRUCTION>

## Backlog.md Workflow

This project uses Backlog.md for task and project management.

**At the beginning of each conversation in this project, run `backlog instructions overview` before answering or taking action. Re-read it only if you have not read it yet in the current conversation.**

Use the overview to decide whether to search, read, create, or update Backlog tasks.

Before task lifecycle actions, read the matching detailed guide:
- `backlog instructions task-creation` before creating or splitting tasks
- `backlog instructions task-execution` before planning, changing status or assignee, adding a plan or implementation notes, or implementing task work
- `backlog instructions task-finalization` before checking acceptance criteria, writing final summaries, or moving tasks to terminal statuses

Use `backlog <command> --help` before running unfamiliar commands. Help shows options, fields, and examples.

Do not edit Backlog task, draft, document, decision, or milestone markdown files directly. Use the `backlog` CLI so metadata, relationships, and history stay consistent.

</CRITICAL_INSTRUCTION>
<!-- BACKLOG.MD GUIDELINES END -->

## Orchestrator and MPC implementation

- Start with `CONTROL-AGENTS.md` for the implemented workflow and its limitations.
- All agent implementations belong under `src/agents/`; MPC-owned scientific code belongs under `src/agents/mpc_supervisor/tools/`. See `src/agents/AGENTS.md` and `src/agents/README.md`.
- Roles: `src/agents/orchestrator/`, `src/agents/mpc_supervisor/`, and `src/agents/lv_failure_database/`; each has scoped `AGENTS.md` and `skills/policy.md`. The database role has a bounded LLM curation loop (`curation.py`) that drafts from human-supplied excerpts only, with hash-bound human review and manual merge. Its wrappers reuse the separate sibling `lv-failure-db/` repository and build only in draft workspaces; canonical data, site and daily updates stay there. Human-controlled curated merge/publication is not exposed as an agent tool.
- Shared contracts, model adapter, run store and shared instructions: `src/agents/control/`.
- The older mission-planner remains under `src/agents/mission_planner/`. DOE code is consolidated under `src/agents/mpc_supervisor/tools/doe/`. Old engine/DOE/MPC/simulation package paths and `sensitivity_doe_agent/` are compatibility forwarders only, not implementation roots.
- Human entry point: `scripts/control_agents.py`. Approval and final review are host actions, never model tools.
- All scientific workstreams are under `src/agents/mpc_supervisor/tools/`: `engines/`, `doe/`, `mpc/`, `simulations/`, and `matlab/` (including its tests). The CLI registers the simple-v1 tools (`tools/registry.py`; see `tools/README.md`); other tool versions block. Missing tools must block, not return placeholder success. Do not wire in the old mission-planner placeholders.
- Test with `.venv/bin/python -m unittest discover -s tests -p 'test_control*.py' -v` and `.venv/bin/python -m unittest discover -s tests -p 'test_lv_*.py' -v` and `-p 'test_simple_tools.py'`. Install deps with `.venv/bin/pip install -r requirements.txt`.
- Never put API keys in specs or logs. `.agent-runs/` is local, gitignored state; do not treat it as authenticated or tamper-proof storage.

