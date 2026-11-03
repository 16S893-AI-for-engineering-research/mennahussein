# LV Failure Database (live, trial)

Orbital launch-vehicle failures (failure to reach orbit), built from
McDowell's GCAT launch list and updated daily by GitHub Actions.

- **Data:** `data/lv_failures/lv_failures_orbital_2000_to_end.csv` (one row per GCAT launch tag)
- **Summary:** `data/lv_failures/lv_failures_summary.json` (counts by event type and country code)
- **Build:** `python scripts/build_lv_failure_db.py [--refresh] [--end YYYY-MM-DD]`

## Scope and rules

- Orbital launches only (GCAT `LaunchCode` starts with `O`), 2000-01-01 to `--end` (default: today).
- **In-flight failure:** success letter `F`, or `S` with a score below 75 (GCAT's threshold).
- **Pad explosion** (`OE`): kept as its own event type, not counted as an in-flight failure.
- `country_code` is GCAT's `StateCode` for the launch site (e.g. `CN`, `RU`, `US`, `J` for Japan, `GUF` for French Guiana).

## Status

- **Currently GCAT-only.** Subsystem, failure mode, and phase are empty pending source review.
- Two Starship V2 flights (2025-01-16, 2025-03-06) are counted as orbital failures; status still to be confirmed.
- Reproduces the paper window with `--end 2024-07-12`: 117 in-flight failures vs. 118 in Hussein et al. (2025), Acta Astronautica, doi:10.1016/j.actaastro.2025.03.015.

## Sources

- McDowell, GCAT, https://planet4589.org/space/gcat/web/launch/index.html (data updated daily)
- Scoring rules: https://planet4589.org/space/gcat/web/intro/success.html

Data derived from GCAT; check its licence before redistribution.
