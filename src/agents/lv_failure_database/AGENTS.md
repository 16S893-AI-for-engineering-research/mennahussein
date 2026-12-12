# LV failure database role

Follow the repository Backlog workflow and `../AGENTS.md`. This role lives beside
Orchestrator and MPC, not inside the MPC scientific tools. It supplies historical
evidence and draft classifications; it does not select controller settings.

## Ownership and tools

- Canonical role: `src/agents/lv_failure_database/` in mennahussein.
- Canonical database scripts, curated data, website, Git history and daily refresh:
  the separate sibling `lv-failure-db/` repository. Do not duplicate them here.
- `tools/` wraps existing build, validation and site scripts. Validation may read
  the canonical repository; all builds use an explicitly prepared draft workspace.
- Drafts belong under `.agent-runs/<run-id>/database/` in mennahussein. No writes
  to canonical curated records or the live website, Git commits, pushes or
  publication through this role. Site generation is a local preview only.
- No arbitrary shell or script tool, no automatic search/PDF capability, and no
  automatic registration with the experiment orchestrator. A host must explicitly
  supply any future retrieval tool with an approved source scope and budget.
- Curation loop (`curation.py`): evidence comes only from excerpts the human
  puts in the request file. Curation drafts go under `.agent-runs/curation/<run-id>/database/`.

## Delegation contract

Input: research question, case IDs, source snapshot, permitted public sources,
review criteria and finite budget. Stop and ask if required scope is missing.
Output: draft records keyed by GCAT case ID, source citations, uncertainty,
conflicts, validation results and questions for the human. Return structured JSON;
never invent evidence, successful tool calls or approval.

`curation.py` explicitly loads shared guidance, the handoff skill and all local
skills (policy, taxonomy, source appraisal, curation output contract). Instructions
are not a sandbox. The wrapper uses trusted local scripts, finite subprocess
timeouts and separate draft copies; it is not a security boundary against a
malicious local process or script. The curation loop is bounded (1-5 attempts),
validates every claim against supplied quotes and stops for the human.

## Human gate

Draft curation → source/validation report → human review → human-controlled merge
and publication in the database repository. Never mark a new interpretation
reviewed yourself. A source URL or successful validator is not approval. The
existing daily GCAT refresh remains separate from approval of interpretations.
The curation run records a human accept/reject bound to the exact diff hash.
Acceptance does not merge: a human copies approved rows into lv-failure-db.
The experiment approval schema does not authorize database edits.
