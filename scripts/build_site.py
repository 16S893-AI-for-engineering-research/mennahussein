"""Merge GCAT-derived records with curated classifications into the site data.

Inputs:
  data/lv_failures/lv_failures_orbital_2000_to_end.csv   (rebuilt daily, GCAT only)
  data/lv_failures/lv_failures_summary.json
  data/curated/failure_classifications.csv                (human-curated, never auto-written)
Output:
  docs/data/failures.json   (served by GitHub Pages from /docs)
  docs/data/failures.csv    (download link on the site)
Run:  python scripts/build_site.py
"""

from __future__ import annotations

import csv
import json
import shutil
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "lv_failures" / "lv_failures_orbital_2000_to_end.csv"
SUMMARY = ROOT / "data" / "lv_failures" / "lv_failures_summary.json"
CUR = ROOT / "data" / "curated" / "failure_classifications.csv"
DOCS = ROOT / "docs" / "data"

CURATED_FIELDS = ["subsystem", "failure_mode", "phase", "failure_time_s",
                  "propulsion_detail", "verification", "source_url",
                  "review_status", "notes"]


def load_curated() -> dict[str, dict]:
    with CUR.open(encoding="utf-8") as fh:
        return {r["case_id"]: r for r in csv.DictReader(fh)}


def build_records() -> list[dict]:
    curated = load_curated()
    records = []
    with DB.open(encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            c = curated.get(r["case_id"], {})
            rec = {k: r[k] for k in r}
            for k in CURATED_FIELDS:
                rec[k] = c.get(k, "")
            rec["year"] = int(r["launch_date"][:4])
            records.append(rec)
    return records


def counts(records: list[dict], key: str) -> dict:
    return dict(Counter((r[key] or "Unknown") for r in records).most_common())


def main() -> None:
    records = build_records()
    failures = [r for r in records if r["event_type"] in ("failure", "failure_partial")]
    pads = [r for r in records if r["event_type"] == "pad_explosion"]
    summary = json.loads(SUMMARY.read_text(encoding="utf-8"))

    by_year = Counter(r["year"] for r in failures)
    payload = {
        "meta": {
            "scope": summary["scope"],
            "in_flight_failures": len(failures),
            "pad_explosions": len(pads),
            "paper_table1_total": summary["paper_table1_total"],
            "curated_rows": sum(1 for r in failures if r["review_status"]),
            "reviewed_rows": sum(1 for r in failures if r["review_status"] == "reviewed"),
        },
        "by_year": {str(y): by_year.get(y, 0) for y in range(2000, max(by_year) + 1)},
        "by_country": counts(failures, "country_code"),
        "by_vehicle": dict(Counter(r["vehicle"] for r in failures).most_common(20)),
        "by_subsystem": counts(failures, "subsystem"),
        "by_review_status": counts(failures, "review_status"),
        "records": records,
    }

    if DOCS.exists():
        shutil.rmtree(DOCS)
    DOCS.mkdir(parents=True)
    (DOCS / "failures.json").write_text(json.dumps(payload, indent=1), encoding="utf-8")
    shutil.copy(DB, DOCS / "failures.csv")
    print(f"wrote {DOCS / 'failures.json'} ({len(records)} records, {len(failures)} failures)")


if __name__ == "__main__":
    main()
