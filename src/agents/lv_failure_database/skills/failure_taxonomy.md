# Source-backed LV failure taxonomy

Use the external database's `data/curated/README.md` and validator as the schema
of record. Do not silently invent categories or alter GCAT failure definitions.

- `case_id` is GCAT Launch_Tag, not a guessed vehicle/date identifier.
- Distinguish in-flight failure, partial failure and pad explosion using the
  existing GCAT build rules; a pad explosion is not an in-flight failure.
- Classify the first supported failure, not merely a downstream symptom.
- Subsystems: Propulsion, GNC, Electrical, Structure, Separation, Software,
  Unknown (or blank). A GCAT FailCode alone is not proof of root cause.
- Phases: Liftoff, Ascent, Stage 1, Stage 2, Stage 3, Upper stage, Fairing,
  Separation, Unknown (or blank).
- Record failure mode, propulsion detail and first-anomaly time only where
  supported. Missing onset time/severity remains unknown, never inferred from
  launch outcome. Keep simulation assumptions outside historical fields.
- Verification labels: gcat_only, single_source, two_source, unverified (or blank).
  Explain whether sources are independent. Verification is not human review.
- `review_status`: draft for proposed changes; reviewed only by human action.
  Preserve source_url and rationale in notes, including disagreements with GCAT.

The existing validator checks IDs, several enums and a source URL for reviewed
rows. It does not verify source truth, approval identity, all field semantics or
physical consistency. Report those limits rather than overstating its result.
