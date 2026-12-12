# Curation output contract

Return EXACTLY one JSON object with these keys:

```json
{
  "proposals": [
    {"case_id": "2015-F02", "field": "propulsion_detail", "value": "Feed",
     "evidence": [{"id": "E1", "quote": "exact words copied from the E1 excerpt"}],
     "certainty": "medium", "rationale": "[E1] title, locator: why this supports the value"}
  ],
  "unresolved": [
    {"case_id": "2015-F02", "field": "failure_time_s", "reason": "No supplied excerpt states the anomaly time"}
  ],
  "conflicts": ["E1 and E3 disagree on ...; kept E1 (primary_report)"],
  "questions": ["One concrete question for the human, if any"]
}
```

Rules checked by the host:
- Every requested (case_id, field) pair appears exactly once, either in `proposals` or in `unresolved`.
- `evidence[].id` must be a supplied evidence item linked to that case. `quote` must be an exact substring of its excerpt, at least 12 characters long.
- `certainty` is `medium` or `high`. Put low-certainty items in `unresolved`.
- Values must use the allowed vocabularies given in the payload. `failure_time_s` is a number of seconds after liftoff. `failure_mode` is short free text (at most 120 characters).
- Do not propose `review_status`, `verification`, `source_url` or `notes`. The host sets those for the draft.
- On a retry, fix the issues named in `feedback`. Do not add case IDs or fields.
