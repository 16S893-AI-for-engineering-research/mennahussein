"""Failure-case sampler (pre-agent DOE): DB cases + synthetic ranges -> draft specs.

1. Select historical cases from lv-failure-db by curated subsystem/phase and GCAT
   event_type. These are OBSERVED/curated labels used only to choose scenarios.
2. Draw synthetic failure parameters by seeded Latin hypercube (scipy.stats.qmc).
3. Write case_set.json (for Gate 1 human review) and one draft experiment spec
   per sample. Specs are drafts: each still needs create -> approve -> run.

Historical records are not telemetry. Onset time and residual thrust are
synthetic and labelled as such; they are never written back to the database.
"""
from __future__ import annotations

import csv
import json
import math
from pathlib import Path

from ....control.contracts import clone, spec_hash, validate_spec
from ..vertical_model import parse_engine_state, parse_spec

PARAMS = {"failure_onset_s", "residual_thrust_fraction"}
FILTERS = {"subsystem", "phase", "event_type"}
GCAT = "data/lv_failures/lv_failures_orbital_2000_to_end.csv"
CURATED = "data/curated/failure_classifications.csv"


def _rows(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def load_cases(repository):
    repo = Path(repository)
    curated = {r["case_id"]: r for r in _rows(repo / CURATED)}
    cases = []
    for g in _rows(repo / GCAT):
        c = curated.get(g["case_id"], {})
        cases.append({"case_id": g["case_id"], "launch_date": g["launch_date"], "vehicle": g["vehicle"],
                      "event_type": g["event_type"], "gcat_failcode_raw": g["gcat_failcode_raw"],
                      "subsystem": c.get("subsystem", ""), "phase": c.get("phase", ""),
                      "review_status": c.get("review_status", "")})
    return cases


def validate_config(cfg):
    keys = {"schema_version", "seed", "n_samples", "filters", "parameters", "base_spec", "max_per_case"}
    if not isinstance(cfg, dict) or set(cfg) != keys:
        raise ValueError("Sampler config needs exactly: " + ", ".join(sorted(keys)))
    if cfg["schema_version"] != 1:
        raise ValueError("schema_version must be 1")
    if type(cfg["seed"]) is not int or type(cfg["n_samples"]) is not int or not 1 <= cfg["n_samples"] <= 500:
        raise ValueError("seed must be an int and n_samples 1-500")
    if type(cfg["max_per_case"]) is not int or cfg["max_per_case"] < 1:
        raise ValueError("max_per_case must be a positive int")
    f = cfg["filters"]
    if not isinstance(f, dict) or not set(f) <= FILTERS or not all(
            isinstance(v, list) and v and all(isinstance(x, str) for x in v) for v in f.values()):
        raise ValueError("filters: optional subsystem/phase/event_type lists of strings")
    p = cfg["parameters"]
    if not isinstance(p, dict) or set(p) != PARAMS:
        raise ValueError("parameters must give ranges for: " + ", ".join(sorted(PARAMS)))
    for name, rng in p.items():
        if (not isinstance(rng, list) or len(rng) != 2 or
                not all(type(x) in (int, float) and math.isfinite(x) for x in rng) or rng[0] > rng[1]):
            raise ValueError(f"{name} range must be [low, high]")
    if not 0 <= p["residual_thrust_fraction"][0] <= p["residual_thrust_fraction"][1] <= 1:
        raise ValueError("residual_thrust_fraction must lie in [0, 1]")
    if p["failure_onset_s"][0] < 0:
        raise ValueError("failure_onset_s must be >= 0")
    return cfg


def sample(cfg, base_spec, cases):
    """Pure function: returns (case_set, specs). Deterministic for a given seed."""
    from scipy.stats import qmc
    import numpy as np
    cfg = validate_config(clone(cfg))
    base = validate_spec(base_spec)
    parse_spec(base)
    if base["propulsion_input"]["kind"] != "engine_state":
        raise ValueError("base_spec must use an engine_state propulsion input")
    t_final = base["model"]["t_final_s"]
    if cfg["parameters"]["failure_onset_s"][1] > t_final:
        raise ValueError("failure_onset_s range exceeds the base spec's t_final_s")
    pool = [c for c in cases if all(c[k] in v for k, v in cfg["filters"].items())]
    if not pool:
        raise ValueError("No database cases match the filters")
    rng = np.random.default_rng(cfg["seed"])
    order = list(rng.permutation(len(pool)))
    capacity = len(pool) * cfg["max_per_case"]
    if cfg["n_samples"] > capacity:
        raise ValueError(f"n_samples exceeds {len(pool)} matching cases x max_per_case")
    chosen = [pool[order[i % len(pool)]] for i in range(cfg["n_samples"])]
    names = sorted(PARAMS)
    lhs = qmc.LatinHypercube(d=len(names), seed=cfg["seed"]).random(cfg["n_samples"])
    lo = [cfg["parameters"][n][0] for n in names]
    hi = [cfg["parameters"][n][1] for n in names]
    unit = np.asarray(lo) + lhs * (np.asarray(hi) - np.asarray(lo))  # allows fixed ranges
    specs, rows = [], []
    for i, (case, vals) in enumerate(zip(chosen, unit)):
        synth = {n: round(float(v), 4) for n, v in zip(names, vals)}
        spec = clone(base)
        spec["propulsion_input"]["values"].update(synth)
        parse_engine_state(spec["propulsion_input"]["values"])
        spec["objective"] = (f"Sample {i + 1:03d}: scenario motivated by GCAT case {case['case_id']} "
                             f"({case['vehicle']}, {case['subsystem'] or 'subsystem unknown'}, "
                             f"{case['phase'] or 'phase unknown'}). Onset time and residual thrust are "
                             f"SYNTHETIC LHS draws, not historical measurements.")
        spec = validate_spec(spec)
        name = f"sample_{i + 1:03d}_{case['case_id']}.json"
        specs.append((name, spec))
        rows.append({"sample": i + 1, "spec_file": f"specs/{name}", "spec_hash": spec_hash(spec),
                     "observed": {k: case[k] for k in ["case_id", "launch_date", "vehicle",
                                                       "event_type", "gcat_failcode_raw"]},
                     "curated": {"subsystem": case["subsystem"], "phase": case["phase"],
                                 "review_status": case["review_status"]},
                     "synthetic": synth})
    case_set = {"schema_version": 1, "status": "draft: needs Gate 1 human review",
                "config": cfg, "base_spec_hash": spec_hash(base), "matching_cases": len(pool),
                "method": "scipy.stats.qmc.LatinHypercube, seeded; cases by seeded permutation",
                "samples": rows}
    return case_set, specs


def write(out_dir, case_set, specs):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=False)
    (out / "specs").mkdir()
    for name, spec in specs:
        (out / "specs" / name).write_text(json.dumps(spec, indent=2) + "\n")
    (out / "case_set.json").write_text(json.dumps(case_set, indent=2) + "\n")
    return out
