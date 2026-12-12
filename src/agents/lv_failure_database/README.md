# LV failure database agent role

Canonical home: `mennahussein/src/agents/lv_failure_database/`, alongside
Orchestrator and MPC, following the overview's database-agent ownership.

This package provides a **role/tool facade**, explicitly loaded skills, wrappers
for existing database scripts and a **bounded LLM curation loop** that drafts
classifications from evidence excerpts you supply. It has no retrieval service,
no automatic merge/publication and no orchestrator dispatch. Model calls happen
only in `curate run`.

```text
lv_failure_database/
  agent.py                   # LVFailureDatabaseAgent: guidance + tool facade
  AGENTS.md                  # scope, ownership, human review boundaries
  skills/policy.md            # evidence, drafts and human handoff
  skills/failure_taxonomy.md  # source-backed classification rules
  skills/source_appraisal.md  # source hierarchy, certainty, citation format
  skills/curation_output.md   # exact JSON output contract checked by the host
  curation.py                # CurationAgent: request -> model -> checked diff -> draft -> review
  tools/__init__.py          # wrappers; no duplicate database implementation
  __main__.py                # manual tool CLI
```

## Separate source of truth

The sibling `lv-failure-db/` retains its scripts, data, curated classifications,
website, Git history and daily GitHub Actions workflow, unchanged. The default
path is resolved from this package, not the shell's current directory. Pass
`--repository /path/to/lv-failure-db` if the checkout lives elsewhere.
The older `mennahussein/scripts/build_lv_failure_db.py` and local data snapshot
are not used by this role.

## Use from mennahussein

```sh
# No network or writes: validate current canonical classifications.
.venv/bin/python -m src.agents.lv_failure_database validate

# Work only in a NEW local draft directory (gitignored).
.venv/bin/python -m src.agents.lv_failure_database prepare .agent-runs/example/database
.venv/bin/python -m src.agents.lv_failure_database validate --workspace .agent-runs/example/database
.venv/bin/python -m src.agents.lv_failure_database site .agent-runs/example/database

# Optional GCAT refresh, explicitly invoked; modifies the draft only.
.venv/bin/python -m src.agents.lv_failure_database build .agent-runs/example/database --refresh --end 2024-07-12
```

`prepare` copies scripts and data, not `.git`, workflows or the live website.
It records initial SHA-256 hashes and source location in a draft manifest. This
manifest is provenance, **not authenticated approval**. Draft data can then be
edited; script changes are rejected. `build` may download GCAT even without
`--refresh` if the copied cache is missing. `site` validates first, then writes
only draft `docs/data/`; it neither serves nor publishes a website. Revalidate
and rebuild the preview after any draft edit. Failed scripts and timeouts raise
errors without automatic retries or fallback success. Default timeout: 300 s
per script, configurable by the host.

Python use:

```python
from src.agents.lv_failure_database import LVFailureDatabaseAgent

role = LVFailureDatabaseAgent()
prompt = role.system_prompt()  # explicitly includes shared and role skills
result = role.tools.validate_curated()
```

## Draft curation agent

1. Copy `examples/lv_failure_database/curation_request.json` and fill in case IDs,
   fields, and evidence items. Each item needs a real URL, title, locator and an
   excerpt you copied yourself. The example contains placeholders, not facts.
2. Configure `LV_AGENT_API_URL`, `LV_AGENT_MODEL` (and `LV_AGENT_API_KEY` if needed).

```sh
.venv/bin/python -m src.agents.lv_failure_database curate create my_request.json
.venv/bin/python -m src.agents.lv_failure_database curate run RUN_ID
.venv/bin/python -m src.agents.lv_failure_database curate show RUN_ID   # diff, quotes, validation
.venv/bin/python -m src.agents.lv_failure_database curate review RUN_ID \
  --diff-hash HASH --decision accept --by 'Your name' --note 'Checked each quote against the source.'
```

The host rejects model output (and retries with the errors, within `max_attempts`
1-5) unless every requested case/field is either proposed or listed as unresolved,
values use the allowed vocabularies, certainty is medium/high, and every quote is
an exact substring of a supplied excerpt linked to that case. Already-filled
fields are not overwritten unless `allow_overwrite` is true. The host sets
`source_url` (strongest cited source type), `verification` (`single_source` or
`two_source` by distinct URLs), `review_status: draft` and an appended note.

The diff is applied to a fresh draft copy and checked with `validate_curated.py`.
Statuses: `awaiting_review`, `no_changes`, `failed` (validator), `awaiting_human`
(model error or budget exhausted), then `accepted`/`rejected`. Exit code 2 means
anything other than `awaiting_review`. Quote matching proves the words are in
the excerpt, not that the excerpt is accurate or supports the value: that is the
human's check. Accepting records the decision only; merge manually by copying
the rows from `draft_csv` into lv-failure-db and setting `review_status` there.

## Human review and limitations

Proposed classifications remain drafts with case IDs, citations, uncertainty and
source conflicts. A human reviews the exact change before manually merging and
publishing through the separate database repository. Existing scheduled GCAT
updates are unchanged and are not approvals of interpretations. Validation is
schema checking, not source verification or human approval. No merge, publish,
commit or approval method is exposed.

The host must explicitly integrate any future delegated model session and tool
permissions. The experiment orchestrator/CLI registry is unchanged. These local
wrappers assume trusted database scripts and a trusted workspace; directory and
symlink checks are safeguards, not an OS sandbox or protection from concurrent
malicious mutation. Use separate sandbox permissions for untrusted execution.

Tests (no network):

```sh
.venv/bin/python -m unittest discover -s tests -p 'test_lv_failure_database.py' -v
```
