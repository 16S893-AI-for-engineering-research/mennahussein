# Curated classifications

`failure_classifications.csv` holds human-reviewed fields for each failure case,
keyed by `case_id` (GCAT Launch_Tag). The daily build never writes this file.

| Column | Meaning |
|---|---|
| `case_id` | GCAT Launch_Tag (must exist in `lv_failures_orbital_2000_to_end.csv`) |
| `subsystem` | Subsystem of first failure: Propulsion, GNC, Electrical, Structure, Separation, Software, Unknown |
| `failure_mode` | Short free-text mode, e.g. "turbopump exhaust structural failure" |
| `phase` | Flight phase: Liftoff, Ascent, Stage 1, Stage 2, Stage 3, Upper stage, Fairing, Separation, Unknown |
| `failure_time_s` | Time of first anomaly (T+ seconds), blank if unknown |
| `propulsion_detail` | For propulsion cases: Feed, Ignition, Cooling, Turbopump, Injector, Combustion, Thrust, Engine-out, Unknown |
| `verification` | `gcat_only`, `single_source`, `two_source`, or `unverified` |
| `source_url` | Primary source for the classification |
| `review_status` | `draft` or `reviewed` |
| `notes` | Short rationale and any disagreement with GCAT FailCode |

Rules
- Leave unknown fields blank. Do not guess.
- `subsystem` may differ from GCAT FailCode; record why in `notes`.
- Every row needs a `source_url` before `review_status` becomes `reviewed`.
