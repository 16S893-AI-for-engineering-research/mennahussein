"""Pre-agent DOE: sample synthetic failure scenarios from lv-failure-db cases.

Writes OUT/case_set.json (review this at Gate 1) and OUT/specs/*.json draft specs.
No model or network calls. Each spec still needs create -> approve -> run.
"""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.agents.control.model import parse_object
from src.agents.mpc_supervisor.tools.doe.failure_cases import load_cases, sample, write


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("config", type=Path, help="Sampler config JSON")
    ap.add_argument("out", type=Path, help="New output directory (must not exist)")
    ap.add_argument("--repository", type=Path, default=ROOT.parent / "lv-failure-db")
    args = ap.parse_args(argv)
    try:
        cfg = parse_object(args.config.read_text())
        base_path = (args.config.parent / cfg["base_spec"]).resolve()
        case_set, specs = sample(cfg, parse_object(base_path.read_text()), load_cases(args.repository))
        case_set["base_spec_file"] = str(base_path)
        write(args.out, case_set, specs)
    except (ValueError, OSError, KeyError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(json.dumps({"out": str(args.out), "samples": len(specs),
                      "matching_cases": case_set["matching_cases"],
                      "next": "Review case_set.json (Gate 1), then create/approve specs individually"}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
