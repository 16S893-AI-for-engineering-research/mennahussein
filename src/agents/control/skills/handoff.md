# Database to experiment handoff: observed vs synthetic

Use this skill whenever failure-database evidence informs an experiment spec or a draft classification.

## Three labels, never mixed

| Label | Meaning | Examples |
|---|---|---|
| `observed` | Stated in a cited source or GCAT record | GCAT Launch_Tag, launch date, FailCode, phase and subsystem from an investigation report |
| `curated_draft` | An interpretation proposed from cited evidence, not yet human-reviewed | A draft `propulsion_detail` from a supplied excerpt |
| `synthetic` | An assumption chosen for simulation | Onset time ranges, thrust-loss severity, engine-state values, seeds |

## Rules

- A case can motivate a scenario. It never supplies telemetry, engine states or a measured thrust curve unless a cited source gives those numbers.
- Blank historical fields (e.g. `failure_time_s`) stay blank in the database. Experiment specs may use synthetic values, but must label them `synthetic` and give the range and why it was chosen.
- Do not copy synthetic values back into curated database fields.
- Keep GCAT FailCode letters as raw codes. Decode them only from GCAT's published definitions, and say that decoding is not root-cause confirmation.
- When handing cases over, list for each case_id which fields are observed, which are curated drafts (with review_status) and which are synthetic.
- Draft classifications are not reviewed data. Experiments that rely on them must say so in their objective or risks.
