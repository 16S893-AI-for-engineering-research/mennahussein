"""Check curated classifications against the GCAT-derived database.

Fails (exit 1) if a curated row points to an unknown case_id, has an invalid
subsystem/phase, or is marked reviewed without a source_url.
Run:  python scripts/validate_curated.py
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "lv_failures" / "lv_failures_orbital_2000_to_end.csv"
CUR = ROOT / "data" / "curated" / "failure_classifications.csv"

SUBSYSTEMS = {"Propulsion", "GNC", "Electrical", "Structure", "Separation", "Software", "Unknown", ""}
PHASES = {"Liftoff", "Ascent", "Stage 1", "Stage 2", "Stage 3", "Upper stage",
          "Fairing", "Separation", "Unknown", ""}
VERIFICATION = {"gcat_only", "single_source", "two_source", "unverified", ""}
REVIEW = {"draft", "reviewed", ""}


def main() -> int:
    with DB.open(encoding="utf-8") as fh:
        db_ids = {r["case_id"] for r in csv.DictReader(fh)}
    errors: list[str] = []
    seen: set[str] = set()
    with CUR.open(encoding="utf-8") as fh:
        for i, r in enumerate(csv.DictReader(fh), start=2):
            cid = r["case_id"].strip()
            if cid in seen:
                errors.append(f"line {i}: duplicate case_id {cid}")
            seen.add(cid)
            if cid not in db_ids:
                errors.append(f"line {i}: case_id {cid} not in database")
            if r["subsystem"] not in SUBSYSTEMS:
                errors.append(f"line {i}: bad subsystem {r['subsystem']!r}")
            if r["phase"] not in PHASES:
                errors.append(f"line {i}: bad phase {r['phase']!r}")
            if r["verification"] not in VERIFICATION:
                errors.append(f"line {i}: bad verification {r['verification']!r}")
            if r["review_status"] not in REVIEW:
                errors.append(f"line {i}: bad review_status {r['review_status']!r}")
            if r["review_status"] == "reviewed" and not r["source_url"].strip():
                errors.append(f"line {i}: reviewed without source_url ({cid})")
    if errors:
        print("\n".join(errors))
        return 1
    print(f"ok: {len(seen)} curated rows validated")
    return 0


if __name__ == "__main__":
    sys.exit(main())
