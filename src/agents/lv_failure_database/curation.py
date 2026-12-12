"""LLM curation loop: draft classifications from human-supplied evidence only.

Flow: create (validate request) -> run (bounded model attempts, strict output
checks, isolated draft CSV + validator) -> human review bound to the diff hash.
Nothing here writes canonical lv-failure-db files, commits or publishes. Merge
of an accepted draft remains a manual human action in that repository.
"""
from __future__ import annotations

import csv
import io
import math
from pathlib import Path
import re
import subprocess
from urllib.parse import urlsplit

from ..control.contracts import clone, nonempty_string, spec_hash
from ..control.store import RunStore, now
from .tools import DatabaseTools

ROOT = Path(__file__).resolve().parent
DEFAULT_RUNS = ROOT.parents[2] / ".agent-runs" / "curation"
CURATED = "data/curated/failure_classifications.csv"
GCAT = "data/lv_failures/lv_failures_orbital_2000_to_end.csv"

VOCAB = {
    "subsystem": ["Propulsion", "GNC", "Electrical", "Structure", "Separation", "Software", "Unknown"],
    "phase": ["Liftoff", "Ascent", "Stage 1", "Stage 2", "Stage 3", "Upper stage",
              "Fairing", "Separation", "Unknown"],
    "propulsion_detail": ["Feed", "Ignition", "Cooling", "Turbopump", "Injector", "Combustion",
                          "Thrust", "Engine-out", "Unknown"],
}
FIELDS = ["subsystem", "failure_mode", "phase", "failure_time_s", "propulsion_detail"]
SOURCE_TYPES = ["primary_report", "official_statement", "technical_secondary",
                "database", "news", "other"]
GCAT_CONTEXT = ["launch_date", "vehicle", "variant", "mission", "event_type", "gcat_failcode_raw"]
MIN_QUOTE = 12


class CurationError(ValueError):
    pass


def skill_prompt():
    paths = [ROOT.parent / "control/skills/shared.md", ROOT.parent / "control/skills/handoff.md",
             ROOT / "AGENTS.md", ROOT / "skills/policy.md", ROOT / "skills/failure_taxonomy.md",
             ROOT / "skills/source_appraisal.md", ROOT / "skills/curation_output.md"]
    return "\n\n".join(p.read_text(encoding="utf-8") for p in paths)


def _norm(text):
    return re.sub(r"\s+", " ", text).strip()


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.reader(fh))
    return rows[0], rows[1:]


def write_csv(path, header, rows):
    buffer = io.StringIO(newline="")
    csv.writer(buffer).writerows([header, *rows])  # default \r\n matches the canonical file
    Path(path).write_text(buffer.getvalue(), encoding="utf-8", newline="")


def validate_request(value, gcat_ids):
    try:
        r = clone(value)
    except (TypeError, ValueError) as exc:
        raise CurationError("Request must be finite JSON") from exc
    keys = {"schema_version", "question", "case_ids", "fields", "evidence",
            "allow_overwrite", "max_attempts"}
    if not isinstance(r, dict) or set(r) != keys:
        raise CurationError("Request needs exactly: " + ", ".join(sorted(keys)))
    if r["schema_version"] != 1 or type(r["schema_version"]) is not int:
        raise CurationError("schema_version must be 1")
    if not nonempty_string(r["question"]):
        raise CurationError("question is required")
    cases = r["case_ids"]
    if (not isinstance(cases, list) or not 1 <= len(cases) <= 50 or
            not all(isinstance(c, str) for c in cases) or len(set(cases)) != len(cases)):
        raise CurationError("case_ids must be 1-50 unique strings")
    unknown = [c for c in cases if c not in gcat_ids]
    if unknown:
        raise CurationError("case_ids not in GCAT database: " + ", ".join(unknown))
    fields = r["fields"]
    if (not isinstance(fields, list) or not fields or len(set(fields)) != len(fields) or
            any(f not in FIELDS for f in fields)):
        raise CurationError("fields must be unique values from " + ", ".join(FIELDS))
    if type(r["allow_overwrite"]) is not bool:
        raise CurationError("allow_overwrite must be true or false")
    if type(r["max_attempts"]) is not int or not 1 <= r["max_attempts"] <= 5:
        raise CurationError("max_attempts must be an integer from 1 to 5")
    evidence = r["evidence"]
    if not isinstance(evidence, list) or not 1 <= len(evidence) <= 100:
        raise CurationError("evidence must list 1-100 items")
    ids = set()
    for item in evidence:
        need = {"id", "case_ids", "url", "title", "source_type", "locator", "excerpt"}
        if not isinstance(item, dict) or set(item) != need:
            raise CurationError("Each evidence item needs exactly: " + ", ".join(sorted(need)))
        if not isinstance(item["id"], str) or not re.fullmatch(r"E[0-9]{1,3}", item["id"]) or item["id"] in ids:
            raise CurationError("Evidence IDs must be unique, like E1")
        ids.add(item["id"])
        linked = item["case_ids"]
        if (not isinstance(linked, list) or not linked or
                not all(isinstance(c, str) and c in cases for c in linked)):
            raise CurationError(f"{item['id']}: case_ids must be requested cases")
        url = urlsplit(item["url"]) if isinstance(item["url"], str) else None
        if not url or url.scheme not in {"https", "http"} or not url.hostname:
            raise CurationError(f"{item['id']}: url must be an http(s) URL")
        if item["source_type"] not in SOURCE_TYPES:
            raise CurationError(f"{item['id']}: source_type must be one of " + ", ".join(SOURCE_TYPES))
        for key in ["title", "locator", "excerpt"]:
            if not nonempty_string(item[key]):
                raise CurationError(f"{item['id']}: {key} is required")
        if len(item["excerpt"]) > 20000:
            raise CurationError(f"{item['id']}: excerpt longer than 20000 characters")
    return r


def check_output(request, current, out):
    """Return (proposals, errors). Errors become retry feedback."""
    errors = []
    if not isinstance(out, dict) or set(out) != {"proposals", "unresolved", "conflicts", "questions"}:
        return [], ["Return exactly keys proposals, unresolved, conflicts, questions"]
    for key in ["proposals", "unresolved", "conflicts", "questions"]:
        if not isinstance(out[key], list):
            errors.append(f"{key} must be a list")
    if errors:
        return [], errors
    if not all(nonempty_string(x) for x in out["conflicts"] + out["questions"]):
        errors.append("conflicts and questions must be nonempty strings")
    evidence = {e["id"]: e for e in request["evidence"]}
    wanted = {(c, f) for c in request["case_ids"] for f in request["fields"]}
    seen = {}
    for u in out["unresolved"]:
        if (not isinstance(u, dict) or set(u) != {"case_id", "field", "reason"} or
                not nonempty_string(u.get("reason"))):
            errors.append("unresolved items need exactly case_id, field, reason")
            continue
        seen.setdefault((u["case_id"], u["field"]), []).append("unresolved")
    proposals = []
    for i, p in enumerate(out["proposals"]):
        tag = f"proposals[{i}]"
        need = {"case_id", "field", "value", "evidence", "certainty", "rationale"}
        if not isinstance(p, dict) or set(p) != need:
            errors.append(f"{tag}: needs exactly " + ", ".join(sorted(need)))
            continue
        pair = (p["case_id"], p["field"])
        seen.setdefault(pair, []).append("proposal")
        if pair not in wanted:
            errors.append(f"{tag}: {pair} was not requested")
            continue
        field, value = p["field"], p["value"]
        if field in VOCAB:
            if value not in VOCAB[field]:
                errors.append(f"{tag}: {field} must be one of " + ", ".join(VOCAB[field]))
                continue
            text = value
        elif field == "failure_time_s":
            if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= 100000:
                errors.append(f"{tag}: failure_time_s must be seconds after liftoff (0-100000)")
                continue
            text = str(int(value)) if float(value).is_integer() else repr(float(value))
        else:
            if not nonempty_string(value) or len(value) > 120 or "\n" in value:
                errors.append(f"{tag}: failure_mode must be one line, at most 120 characters")
                continue
            text = value.strip()
        if p["certainty"] not in {"medium", "high"}:
            errors.append(f"{tag}: certainty must be medium or high; put low certainty in unresolved")
        if not nonempty_string(p["rationale"]):
            errors.append(f"{tag}: rationale is required")
        cites = p["evidence"]
        if not isinstance(cites, list) or not cites:
            errors.append(f"{tag}: cite at least one evidence item")
            continue
        for c in cites:
            if not isinstance(c, dict) or set(c) != {"id", "quote"}:
                errors.append(f"{tag}: evidence entries need exactly id, quote")
                continue
            item = evidence.get(c["id"])
            if item is None:
                errors.append(f"{tag}: {c['id']!r} is not a supplied evidence ID")
            elif p["case_id"] not in item["case_ids"]:
                errors.append(f"{tag}: {c['id']} is not linked to {p['case_id']}")
            elif (not isinstance(c["quote"], str) or len(_norm(c["quote"])) < MIN_QUOTE or
                  _norm(c["quote"]) not in _norm(item["excerpt"])):
                errors.append(f"{tag}: quote is not an exact excerpt of {c['id']} (min {MIN_QUOTE} chars)")
        old = current.get(p["case_id"], {}).get(field, "")
        if old.strip() and old.strip() != text and not request["allow_overwrite"]:
            errors.append(f"{tag}: {field} already filled ({old!r}); overwrite not allowed, use unresolved")
        proposals.append({**clone(p), "value_text": text, "old": old})
    for pair in sorted(wanted):
        if len(seen.get(pair, [])) != 1:
            errors.append(f"{pair} must appear exactly once in proposals or unresolved")
    for pair in seen:
        if pair not in wanted:
            errors.append(f"{pair} was not requested")
    return proposals, sorted(set(errors), key=errors.index)


def build_diff(request, header, rows, proposals, run_id):
    """Row-level changes, including host-set provenance fields. Pure function."""
    rank = {t: i for i, t in enumerate(SOURCE_TYPES)}
    evidence = {e["id"]: e for e in request["evidence"]}
    index = {r[0]: dict(zip(header, r)) for r in rows}
    diff = []
    for case_id in request["case_ids"]:
        mine = [p for p in proposals if p["case_id"] == case_id and p["value_text"] != p["old"].strip()]
        if not mine:
            continue
        before = index.get(case_id, {h: "" for h in header} | {"case_id": case_id})
        after = dict(before)
        cited = [evidence[c["id"]] for p in mine for c in p["evidence"]]
        for p in mine:
            after[p["field"]] = p["value_text"]
        best = min(cited, key=lambda e: rank[e["source_type"]])
        urls = {e["url"] for e in cited}
        after["source_url"] = best["url"]
        after["verification"] = "two_source" if len(urls) >= 2 else "single_source"
        after["review_status"] = "draft"
        summary = "; ".join(f"{p['field']}={p['value_text']} [{','.join(c['id'] for c in p['evidence'])}]"
                            for p in mine)
        prior = before.get("notes", "").strip()
        after["notes"] = (prior + " | " if prior else "") + f"Agent draft {run_id[:8]}: {summary}"
        changes = {k: {"old": before.get(k, ""), "new": after[k]} for k in header if before.get(k, "") != after[k]}
        diff.append({"case_id": case_id, "new_row": case_id not in index, "changes": changes,
                     "citations": [{"field": p["field"], "certainty": p["certainty"],
                                    "rationale": p["rationale"],
                                    "evidence": [{**c, "url": evidence[c["id"]]["url"],
                                                  "source_type": evidence[c["id"]]["source_type"]}
                                                 for c in p["evidence"]]} for p in mine]})
    return diff


def apply_diff(path, diff):
    header, rows = read_csv(path)
    index = {r[0]: i for i, r in enumerate(rows)}
    for change in diff:
        if change["case_id"] in index:
            row = dict(zip(header, rows[index[change["case_id"]]]))
        else:
            row = {h: "" for h in header}
        for key, value in change["changes"].items():
            row[key] = value["new"]
        line = [row[h] for h in header]
        if change["case_id"] in index:
            rows[index[change["case_id"]]] = line
        else:
            rows.append(line)
    write_csv(path, header, rows)


class CurationAgent:
    """Bounded draft-curation loop. Model must implement complete(system, payload)."""

    def __init__(self, model=None, *, repository=None, runs_dir=None, timeout=300):
        self.model = model
        self.tools = DatabaseTools(repository, timeout=timeout)
        self.store = RunStore(runs_dir or DEFAULT_RUNS)

    def _canonical(self):
        repo = self.tools.repository
        gheader, gcat_rows = read_csv(repo / GCAT)
        gcat = {r[0]: dict(zip(gheader, r)) for r in gcat_rows}
        header, rows = read_csv(repo / CURATED)
        if header[0] != "case_id" or not set(FIELDS) <= set(header):
            raise CurationError("Curated CSV header does not match the expected schema")
        return gcat, header, rows

    def create(self, request):
        gcat, *_ = self._canonical()
        state = self.store.create(validate_request(request, set(gcat)))
        self.store.event(state, "created", {"request_hash": spec_hash(state["spec"])})
        return clone(state)

    def status(self, run_id):
        return self.store.load(run_id)

    def run(self, run_id):
        with self.store.locked(run_id) as state:
            if state["status"] != "draft":
                raise CurationError("A curation run executes once; create a new run to retry")
            if self.model is None:
                raise CurationError("No JSON model configured")
            request = state["spec"]
            gcat, header, rows = self._canonical()
            current = {r[0]: dict(zip(header, r)) for r in rows}
            snapshot = {"curated_sha256": spec_hash([header, *rows]),
                        "repository": str(self.tools.repository)}
            state["status"] = "running"
            self.store.event(state, "execution_started", snapshot)
            system = skill_prompt()
            feedback = None
            report = None
            for attempt in range(1, request["max_attempts"] + 1):
                payload = {
                    "request": request, "attempt": attempt,
                    "remaining_attempts": request["max_attempts"] - attempt + 1,
                    "feedback": feedback, "allowed_values": VOCAB,
                    "cases": {c: {"gcat": {k: gcat[c].get(k, "") for k in GCAT_CONTEXT},
                                  "curated": current.get(c)} for c in request["case_ids"]},
                }
                self.store.event(state, "model_request", {"role": "lv_failure_database",
                                                          "system": system, "payload": payload})
                try:
                    out = clone(self.model.complete(system, clone(payload)))
                except Exception as exc:
                    self.store.event(state, "model_error", {"type": type(exc).__name__, "message": str(exc)})
                    report = {"status": "awaiting_human", "reason": f"{type(exc).__name__}: {exc}",
                              "attempts": attempt}
                    break
                self.store.event(state, "model_response", {"response": out})
                proposals, errors = check_output(request, current, out)
                if errors:
                    feedback = {"errors": errors}
                    self.store.event(state, "attempt_failed", {"attempt": attempt, "errors": errors})
                    continue
                diff = build_diff(request, header, rows, proposals, run_id)
                report = {"status": "awaiting_review", "attempts": attempt, "diff": diff,
                          "diff_hash": spec_hash(diff), "unresolved": out["unresolved"],
                          "conflicts": out["conflicts"], "questions": out["questions"],
                          "snapshot": snapshot}
                break
            else:
                report = {"status": "awaiting_human", "reason": "Attempt budget exhausted",
                          "attempts": request["max_attempts"], "last_feedback": feedback}
            if report["status"] == "awaiting_review":
                report.update(self._draft(run_id, report["diff"]))
                if not report["validation"]["passed"]:
                    report["status"] = "failed"
                    report["reason"] = "Draft failed validate_curated.py; cannot be approved"
                elif not report["diff"]:
                    report["status"] = "no_changes"
                    report["reason"] = "No field changes proposed; see unresolved"
            state["report"] = report
            state["status"] = report["status"]
            self.store.event(state, "execution_finished", {"status": state["status"],
                                                           "diff_hash": report.get("diff_hash")})
            return clone(state)

    def _draft(self, run_id, diff):
        workspace = self.tools.prepare_workspace(self.store.directory(run_id) / "database")
        apply_diff(workspace / CURATED, diff)
        try:
            result = self.tools.validate_curated(workspace)
            validation = {"passed": True, "stdout": result.stdout[-4000:]}
        except subprocess.CalledProcessError as exc:
            validation = {"passed": False, "returncode": exc.returncode,
                          "stdout": (exc.stdout or "")[-4000:], "stderr": (exc.stderr or "")[-4000:]}
        return {"workspace": str(workspace), "draft_csv": str(workspace / CURATED),
                "validation": validation}

    def review(self, run_id, *, diff_hash, decision, reviewer, note):
        """Human-only host action. Records a decision; never writes canonical data."""
        with self.store.locked(run_id) as state:
            if state["status"] != "awaiting_review":
                raise CurationError("Only a validated draft awaiting review can be reviewed")
            if decision not in {"accept", "reject"} or not nonempty_string(reviewer) or not nonempty_string(note):
                raise CurationError("Review requires accept/reject, reviewer and note")
            report = state["report"]
            if diff_hash != report["diff_hash"] or spec_hash(report["diff"]) != diff_hash:
                raise CurationError("Diff hash mismatch: review the current diff first")
            state["review"] = {"decision": decision, "diff_hash": diff_hash, "reviewer": reviewer,
                               "note": note, "at": now(),
                               "merge": "manual: copy approved rows into lv-failure-db yourself"}
            state["status"] = "accepted" if decision == "accept" else "rejected"
            self.store.event(state, "human_review", state["review"])
            return clone(state)
