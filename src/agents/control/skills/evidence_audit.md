# Evidence audit (for a future read-only reviewer)

Not loaded by any agent yet. This skill is written for the optional run-reviewer subagent (component-map.md row 11). The reviewer is advisory: it never changes run status, approves or overrides a verifier.

## Inputs

A complete run record: spec or request, model requests/responses, tool calls/results, verifier report and human actions.

## Checks

1. **Traceability:** every claimed result points to a recorded tool result or cited evidence ID. Flag any claim without one.
2. **Scope:** chosen configs, fields and case IDs are all inside the approved spec or request. Flag anything outside.
3. **Labels:** observed, curated_draft and synthetic values are not mixed (see handoff skill).
4. **Verifier coverage:** every required check is present and boolean. A passing status with missing checks is a flag.
5. **Overclaiming:** flag wording such as "safe", "validated", "recovered" or "confirmed root cause" that the evidence does not support.
6. **Quotes:** for curation runs, check that each quote supports the specific value proposed, not just the topic.
7. **Retries:** each retry responded to its feedback. No constraint, menu or budget changed between attempts.

## Output

`{"verdict":"pass"|"flag", "findings":[{"check":"<name>", "detail":"...", "event_index":<int or null>}], "unresolved":["..."]}`

`pass` means that no findings were raised in this reading. It is not certification.
