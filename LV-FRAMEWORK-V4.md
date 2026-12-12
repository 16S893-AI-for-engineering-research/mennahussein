# LV framework v4 — proposed design, not deployed automation

## Two charts
- `assets/figure/lv_overview_v4.png`: ownership, tools, skills and staged scope.
- `assets/figure/lv_setup_v4.png`: human-gated research workflow.
- SVG versions accompany both. Regenerate using `.venv/bin/python scripts/render_lv_framework_v4.py`.

## Minimum implementable architecture

Start with one main orchestrator session. Run specialist jobs sequentially, not a persistent multi-agent swarm. The database and experiment roles can be delegated subagents with separate context, tool permissions and outputs. An optional reviewer provides another reading, not mathematical certification.

| Role | Bounded output | Write authority proposed |
|---|---|---|
| Orchestrator | Task plan, approval references, run manifest | Task/run state, not approvals on the user's behalf |
| Database agent | Draft classifications with case IDs, citations, uncertainty | Draft area; curated merge requires approval |
| Experiment agent | Scenario spec, numerical results and logs | Dedicated run directory; no changes to approved limits |
| Review subagent | Evidence audit and unresolved issues | Review report only |

Literature review is a workflow, not just a retrieval tool: search/fetch/PDF extraction are tools; source appraisal and taxonomy are skills; the agent synthesizes a draft; the human approves disputed or consequential classifications. Retrieved text is evidence, not executable instructions.

The existing database update workflow is code-based automation. The proposed curator uses its build/validation/site scripts; an LLM is not needed for every scheduled refresh. Keep automatic GCAT refresh distinct from approval of curated interpretations. These diagrams do not assert that curation agents, new skills or approval enforcement already exist.

## Human gate implementation

1. Save a draft spec: case IDs, source snapshot, synthetic parameter ranges, allowed configurations, hard limits, test tolerances, seeds and finite run/retry budget.
2. Human reviews it. Record approver, timestamp and exact spec hash/version through a human-controlled approval action.
3. A runner checks approval matches the spec before running. Modified scope, limits or budgets invalidate that approval. Agent-generated prose saying 'approved' is insufficient.
4. Permit bounded retries inside the approved spec. On missing inputs, failed checks, timeout or budget exhaustion, return an exception report and stop; never silently relax constraints.
5. Human accepts, revises or stops. Accepted curated edits may be published and experiment evidence archived. Revision requires a new spec and approval; stopping archives failure evidence without labeling it a success.

This is an offline research process, not a human approval loop inside flight-time MPC. The numerical verifier remains executable code with fixed tests; an LLM review cannot override its failures.

## Current layout update

The overview's database role now has its canonical home at
`mennahussein/src/agents/lv_failure_database/`, alongside `orchestrator/` and
`mpc_supervisor/`. It includes explicitly loaded role/curation skills and wrappers
for the existing external scripts. The sibling `lv-failure-db/` retains scripts,
data, site, Git history and daily updates. Validation can read canonical data;
builds run in isolated drafts under `mennahussein/.agent-runs/<run-id>/database/`.
A bounded curation loop (`curation.py`) now drafts classifications from
human-supplied excerpts and records hash-bound human review. Merge/publication
remains manual; there is no retrieval tool or orchestrator dispatch yet.
See `src/agents/lv_failure_database/README.md` for usage and limitations.

The directory proposal below is historical; `src/agents/` supersedes the earlier
`agents/` proposal. The rendered charts still describe the proposed end-to-end
workflow, not deployed database approval enforcement.

## Original directory proposal (historical)

```text
Agentic/
  AGENTS.md                         # proposed cross-repo ownership and stop rules
  lv-failure-db/
    AGENTS.md                       # proposed DB curation + publication policy
    scripts/                        # existing fetch/build/validation/site tools
    data/curated/                    # existing classifications
  mennahussein/
    AGENTS.md                       # existing Backlog instructions; preserve
    .pi/skills/                     # shared planning/citation/reporting skills
    agents/
      database/                     # proposed role brief + role skill references
      experiment/                   # proposed role brief + role skill references
      reviewer/                     # proposed read-only review brief
    runs/<run-id>/                  # proposed spec, approvals, logs, results, review
```

Keep one canonical copy of each skill and explicitly load/reference it for delegated sessions. Sibling projects do not automatically share skills. Role documents specify permitted tools and owned paths; these instructions are not a security sandbox. Enforce access in the runner/sandbox, allow source domains for DB research, and restrict experiment execution separately. Drawing these charts did not install AGENTS.md, skills, permissions or agents;
the later role/tool implementation is documented in the current layout update above.

## Physics and evidence boundaries

- Historical database records motivate scenarios; they are not telemetry or engine-state measurements. Missing onset times and severities remain unknown; synthetic assumptions must be labeled separately.
- Engine state input: use a suitable forward engine model to produce thrust/mass-flow inputs.
- Thrust profile input: validate units and time base and pass it directly to a compatible trajectory model with the additional required inputs. Do not require a thrust-to-engine inversion: thrust alone generally does not uniquely identify internal engine states.
- The current vertical-flight demonstration is not evidence of a validated spatial 3-DOF plant or mitigation performance. Establish baseline and numerical tests before adding supervisory configuration experiments.
- Tool means callable capability, not guaranteed determinism. Searches, optimizers and seeded simulations require versioning and appropriate repeatability controls.

## Build order

1. Wrap the existing DB scripts; add source-backed draft curation and a recorded approval path.
2. Freeze a small, reviewed scenario set; test the plant/controller/verifier and fixed/rule-based baselines.
3. Add bounded agent-selected MPC configurations; compare with single-shot LLM and an offline search reference over the same menu. The search is a hindsight reference, not a general performance upper-bound guarantee.
4. Later: telemetry-based failure detection, uncertainty estimation and higher-fidelity models. Database enrichment and simulation development can proceed independently with explicit assumptions.
