"""Build the orbital launch-vehicle failure database (failure to reach orbit).

Source: GCAT launch list (McDowell), https://planet4589.org/space/gcat/tsv/launch/launch.tsv
Scope:  orbital launches (LaunchCode starts with 'O'), 2000-01-01 to --end (default: today).
        The paper window (Hussein et al., Acta Astronautica 2025,
        doi:10.1016/j.actaastro.2025.03.015) ends 2024-07-12; use --end 2024-07-12 to reproduce it.

Failure rule (GCAT LaunchCode, success letter + optional score):
  OF / OF<nn>  -> failure (nn = launch success score in %; GCAT treats < 75 as failure)
  OS<nn>, nn < 75 -> failure (partial score below GCAT's threshold)
  OE           -> pad explosion (no launch; kept and flagged, not counted as in-flight failure)

Outputs (data/lv_failures/):
  lv_failures_orbital_2000_to_end.csv
  lv_failures_summary.json

Run:  .venv/bin/python scripts/build_lv_failure_db.py [--refresh] [--end YYYY-MM-DD]
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import re
import urllib.request
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw" / "gcat"
OUT_DIR = ROOT / "data" / "lv_failures"

GCAT_LAUNCH_URL = "https://planet4589.org/space/gcat/tsv/launch/launch.tsv"
GCAT_SITES_URL = "https://planet4589.org/space/gcat/tsv/tables/sites.tsv"
GCAT_LAUNCH_PAGE = "https://planet4589.org/space/gcat/web/launch/index.html"
GCAT_SUCCESS_PAGE = "https://planet4589.org/space/gcat/web/intro/success.html"

START = dt.date(2000, 1, 1)
# Paper window ends 2024-07-12; the database default is today (see --end).
PAPER_END = dt.date(2024, 7, 12)

# Paper's Table 1 total (Hussein et al. 2025); compared against, not forced to match.
PAPER_TOTAL = 118

LAUNCH_RE = re.compile(r"(\d{4}) (\w{3})\s+(\d+)")
CODE_RE = re.compile(r"^([OSDTAMLRNYH])([A-Z])(\d*)")


def fetch_gcat(refresh: bool) -> Path:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    path = RAW_DIR / "launch.tsv"
    if refresh or not path.exists():
        print(f"downloading {GCAT_LAUNCH_URL}")
        with urllib.request.urlopen(GCAT_LAUNCH_URL, timeout=120) as resp:
            path.write_bytes(resp.read())
    return path


def read_gcat(path: Path):
    with path.open(encoding="utf-8", errors="replace") as fh:
        header = fh.readline().lstrip("#").rstrip("\n").split("\t")
        rows = []
        for line in fh:
            if not line.strip() or line.startswith("#"):
                continue
            parts = line.rstrip("\n").split("\t")
            parts += [""] * (len(header) - len(parts))
            rows.append(dict(zip(header, (p.strip() for p in parts))))
    return rows


def parse_date(text: str) -> dt.date | None:
    m = LAUNCH_RE.match(text)
    if not m:
        return None
    month = dt.datetime.strptime(m.group(2), "%b").month
    return dt.date(int(m.group(1)), month, int(m.group(3)))


def classify(launch_code: str) -> tuple[str, str] | None:
    """Return (event_type, score) for failures, or None for non-failures."""
    m = CODE_RE.match(launch_code)
    if not m or m.group(1) != "O":
        return None
    success, digits = m.group(2), m.group(3)
    if success == "E":
        return "pad_explosion", digits or ""
    if success == "F":
        return "failure", digits or "0"
    if success == "S" and digits and int(digits) < 75:
        return "failure_partial", digits
    return None


def fetch_sites(refresh: bool) -> Path:
    path = RAW_DIR / "sites.tsv"
    if refresh or not path.exists():
        print(f"downloading {GCAT_SITES_URL}")
        with urllib.request.urlopen(GCAT_SITES_URL, timeout=120) as resp:
            path.write_bytes(resp.read())
    return path


def load_site_states(path: Path) -> dict[str, str]:
    """GCAT launch-site code -> two-letter StateCode (country), from the sites table."""
    out: dict[str, str] = {}
    with path.open(encoding="utf-8", errors="replace") as fh:
        for line in fh:
            parts = line.rstrip("\n").split("\t")
            if len(parts) > 4 and parts[0] and not parts[0].startswith("#"):
                out.setdefault(parts[0].strip(), parts[4].strip())
    return out


def build(rows: list[dict], end: dt.date, site_states: dict[str, str]) -> list[dict]:
    out = []
    for r in rows:
        tag = r.get("Launch_Tag", "")
        site_key = r.get("Launch_Site", "").strip().rstrip("?")
        date = parse_date(r.get("Launch_Date", ""))
        if not tag or date is None or not (START <= date <= end):
            continue
        hit = classify(r.get("LaunchCode", ""))
        if hit is None:
            continue
        event, score = hit
        out.append({
            "case_id": tag,
            "launch_date": date.isoformat(),
            "vehicle": r.get("LV_Type", ""),
            "variant": r.get("Variant", ""),
            "mission": r.get("Mission", ""),
            "payload": r.get("OrbPay", ""),
            "agency": r.get("Agency", ""),
            "country_code": site_states.get(site_key, ""),
            "launch_site": r.get("Launch_Site", ""),
            "launch_pad": r.get("Launch_Pad", ""),
            "destination": r.get("Dest", ""),
            "gcat_launch_code": r.get("LaunchCode", ""),
            "event_type": event,
            "success_score_pct": score,
            "gcat_failcode_raw": r.get("FailCode", ""),
            "subsystem": "",            # to be classified (not in GCAT)
            "failure_mode": "",         # to be classified (not in GCAT)
            "phase": "",                # to be classified (not in GCAT)
            "source": f"GCAT launch list, Launch_Tag {tag}",
            "source_url": GCAT_LAUNCH_PAGE,
            "verification": "gcat_only",
        })
    out.sort(key=lambda x: (x["launch_date"], x["case_id"]))
    return out


def summarize(records: list[dict], end: dt.date) -> dict:
    by_event = Counter(r["event_type"] for r in records)
    by_country = Counter(r["country_code"] or "Unknown" for r in records)
    by_vehicle = Counter(r["vehicle"] for r in records)
    in_flight = [r for r in records if r["event_type"] != "pad_explosion"]
    return {
        "scope": {
            "orbital_only": True,
            "start": START.isoformat(),
            "end": end.isoformat(),
            "paper_window_end": PAPER_END.isoformat(),
            "source": GCAT_LAUNCH_PAGE,
            "scoring_rules": GCAT_SUCCESS_PAGE,
        },
        "total_records": len(records),
        "in_flight_failures": len(in_flight),
        "pad_explosions": by_event.get("pad_explosion", 0),
        "by_event_type": dict(by_event),
        "paper_table1_total": PAPER_TOTAL,
        "difference_vs_paper": len(in_flight) - PAPER_TOTAL,
        "by_country": dict(by_country.most_common()),
        "top_vehicles": dict(by_vehicle.most_common(15)),
    }


def write_outputs(records: list[dict], summary: dict) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = OUT_DIR / "lv_failures_orbital_2000_to_end.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(records[0].keys()))
        writer.writeheader()
        writer.writerows(records)
    (OUT_DIR / "lv_failures_summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8")
    print(f"wrote {csv_path} ({len(records)} rows)")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true", help="re-download GCAT")
    ap.add_argument("--end", type=dt.date.fromisoformat, default=dt.date.today(),
                    help="last launch date to include (YYYY-MM-DD; default: today)")
    args = ap.parse_args()
    path = fetch_gcat(args.refresh)
    site_states = load_site_states(fetch_sites(args.refresh))
    records = build(read_gcat(path), args.end, site_states)
    summary = summarize(records, args.end)
    write_outputs(records, summary)
    print(json.dumps({k: summary[k] for k in (
        "total_records", "in_flight_failures", "pad_explosions",
        "paper_table1_total", "difference_vs_paper")}, indent=2))


if __name__ == "__main__":
    main()
