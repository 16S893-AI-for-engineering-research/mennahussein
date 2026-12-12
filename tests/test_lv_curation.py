"""Curation-loop tests with a fake database repo and scripted model doubles.

No network, no real model, no canonical lv-failure-db writes. Evidence text here
is invented test fixture data, not historical fact.
"""
import copy
import csv
import hashlib
from pathlib import Path
import tempfile
import unittest

from src.agents.control.contracts import spec_hash
from src.agents.control.guidance import system_prompt
from src.agents.lv_failure_database import CurationAgent, LVFailureDatabaseAgent
from src.agents.lv_failure_database.curation import CurationError, check_output, skill_prompt

HEADER = ["case_id", "subsystem", "failure_mode", "phase", "failure_time_s", "propulsion_detail",
          "verification", "source_url", "review_status", "notes"]
VALIDATOR = '''
import csv, sys
rows = list(csv.DictReader(open("data/curated/failure_classifications.csv", newline="")))
ok = {"Feed","Ignition","Cooling","Turbopump","Injector","Combustion","Thrust","Engine-out","Unknown",""}
bad = [r for r in rows if r["propulsion_detail"] not in ok or r["review_status"] not in {"draft","reviewed",""}]
print("ok" if not bad else "bad"); sys.exit(1 if bad else 0)
'''
EXCERPT = "TEST FIXTURE: the second stage helium tank strut failed at T+139 seconds, releasing pressurant."


class Scripted:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []

    def complete(self, system, payload):
        self.calls.append((system, copy.deepcopy(payload)))
        if not self.responses:
            raise AssertionError("unexpected model call")
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return copy.deepcopy(r)


def good_output():
    return {"proposals": [
        {"case_id": "CASE-A", "field": "propulsion_detail", "value": "Feed",
         "evidence": [{"id": "E1", "quote": "helium tank strut failed"}],
         "certainty": "high", "rationale": "[E1] fixture, p. 1: pressurant feed failure"},
        {"case_id": "CASE-A", "field": "failure_time_s", "value": 139,
         "evidence": [{"id": "E1", "quote": "failed at T+139 seconds"}],
         "certainty": "high", "rationale": "[E1] fixture, p. 1"}],
        "unresolved": [], "conflicts": [], "questions": []}


class CurationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.repo = self.root / "db"
        for d in ["scripts", "data/lv_failures", "data/curated"]:
            (self.repo / d).mkdir(parents=True)
        (self.repo / "scripts/validate_curated.py").write_text(VALIDATOR)
        for name in ["build_lv_failure_db.py", "build_site.py"]:
            (self.repo / "scripts" / name).write_text("print('unused')\n")
        (self.repo / "data/lv_failures/lv_failures_summary.json").write_text("{}")
        (self.repo / "data/lv_failures/lv_failures_orbital_2000_to_end.csv").write_text(
            "case_id,launch_date,vehicle,variant,mission,event_type,gcat_failcode_raw\n"
            "CASE-A,2015-06-28,TestVehicle,1,M1,failure,S2P\nCASE-B,2016-01-01,TestVehicle,1,M2,failure,S1P\n")
        with open(self.repo / "data/curated/failure_classifications.csv", "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(HEADER)
            w.writerow(["CASE-A", "Propulsion", "", "Stage 2", "", "", "gcat_only", "https://gcat.example", "draft", "GCAT S2P"])
        self.runs = self.root / "runs"
        self.request = {
            "schema_version": 1, "question": "Test question", "case_ids": ["CASE-A"],
            "fields": ["propulsion_detail", "failure_time_s"],
            "evidence": [{"id": "E1", "case_ids": ["CASE-A"], "url": "https://report.example/a",
                          "title": "Fixture report", "source_type": "primary_report",
                          "locator": "p. 1", "excerpt": EXCERPT}],
            "allow_overwrite": False, "max_attempts": 2}

    def snapshot(self):
        return {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in self.repo.rglob("*") if p.is_file()}

    def agent(self, *responses):
        model = Scripted(*responses)
        return CurationAgent(model, repository=self.repo, runs_dir=self.runs), model

    def test_success_drafts_diff_validates_and_leaves_canonical_untouched(self):
        before = self.snapshot()
        agent, model = self.agent(good_output())
        run = agent.create(self.request)
        state = agent.run(run["run_id"])
        self.assertEqual(state["status"], "awaiting_review", state["report"])
        diff = state["report"]["diff"]
        self.assertEqual(len(diff), 1)
        changes = diff[0]["changes"]
        self.assertEqual(changes["propulsion_detail"]["new"], "Feed")
        self.assertEqual(changes["failure_time_s"]["new"], "139")
        self.assertEqual(changes["verification"]["new"], "single_source")
        self.assertEqual(changes["source_url"]["new"], "https://report.example/a")
        self.assertNotIn("review_status", changes)  # stays draft
        self.assertTrue(state["report"]["validation"]["passed"])
        draft = Path(state["report"]["draft_csv"])
        with open(draft, newline="") as fh:
            rows = list(csv.DictReader(fh))
        self.assertEqual(rows[0]["propulsion_detail"], "Feed")
        self.assertEqual(self.snapshot(), before)
        system, payload = model.calls[0]
        self.assertIn("Source appraisal and citation format", system)
        self.assertEqual(payload["cases"]["CASE-A"]["gcat"]["gcat_failcode_raw"], "S2P")

    def test_invalid_output_retries_with_feedback_then_succeeds(self):
        bad = good_output()
        bad["proposals"][0]["evidence"][0]["quote"] = "a quote that is not in the excerpt"
        agent, model = self.agent(bad, good_output())
        run = agent.create(self.request)
        state = agent.run(run["run_id"])
        self.assertEqual(state["status"], "awaiting_review")
        self.assertEqual(state["report"]["attempts"], 2)
        self.assertIn("not an exact excerpt", model.calls[1][1]["feedback"]["errors"][0])

    def test_budget_exhaustion_and_model_error_stop_without_draft(self):
        missing = good_output()
        missing["proposals"].pop()
        agent, _ = self.agent(missing, missing)
        state = agent.run(agent.create(self.request)["run_id"])
        self.assertEqual(state["status"], "awaiting_human")
        self.assertIn("budget", state["report"]["reason"])
        self.assertFalse((self.runs / state["run_id"] / "database").exists())
        agent, _ = self.agent(RuntimeError("provider down"))
        state = agent.run(agent.create(self.request)["run_id"])
        self.assertEqual(state["status"], "awaiting_human")

    def test_output_rules(self):
        current = {"CASE-A": {"propulsion_detail": "Turbopump"}}
        cases = [
            (lambda o: o["proposals"][0].update(value="Plumbing"), "must be one of"),
            (lambda o: o["proposals"][0].update(certainty="low"), "certainty"),
            (lambda o: o["proposals"][0]["evidence"][0].update(id="E9"), "not a supplied"),
            (lambda o: o["proposals"][1].update(value=float("nan")), "seconds"),
            (lambda o: o["unresolved"].append({"case_id": "CASE-A", "field": "failure_time_s",
                                               "reason": "dup"}), "exactly once"),
        ]
        for mutate, message in cases:
            out = good_output()
            mutate(out)
            with self.subTest(message=message):
                _, errors = check_output(self.request, {}, out)
                self.assertTrue(any(message in e for e in errors), errors)
        _, errors = check_output(self.request, current, good_output())
        self.assertTrue(any("overwrite not allowed" in e for e in errors), errors)

    def test_unresolved_only_gives_no_changes(self):
        out = {"proposals": [], "conflicts": [], "questions": [],
               "unresolved": [{"case_id": "CASE-A", "field": f, "reason": "not stated"}
                              for f in self.request["fields"]]}
        agent, _ = self.agent(out)
        state = agent.run(agent.create(self.request)["run_id"])
        self.assertEqual(state["status"], "no_changes")

    def test_request_validation(self):
        agent, _ = self.agent()
        for mutate in [lambda r: r.update(case_ids=["NOT-IN-GCAT"]),
                       lambda r: r.update(fields=["review_status"]),
                       lambda r: r["evidence"][0].update(source_type="blog"),
                       lambda r: r["evidence"][0].update(url="file:///etc/passwd"),
                       lambda r: r.update(max_attempts=9)]:
            req = copy.deepcopy(self.request)
            mutate(req)
            with self.assertRaises(CurationError):
                agent.create(req)

    def test_review_is_bound_to_diff_hash_and_single_use(self):
        agent, _ = self.agent(good_output())
        state = agent.run(agent.create(self.request)["run_id"])
        rid, h = state["run_id"], state["report"]["diff_hash"]
        self.assertEqual(h, spec_hash(state["report"]["diff"]))
        with self.assertRaisesRegex(CurationError, "hash mismatch"):
            agent.review(rid, diff_hash="0" * 64, decision="accept", reviewer="Me", note="checked")
        done = agent.review(rid, diff_hash=h, decision="accept", reviewer="Me", note="checked quotes")
        self.assertEqual(done["status"], "accepted")
        self.assertIn("manual", done["review"]["merge"])
        with self.assertRaises(CurationError):
            agent.review(rid, diff_hash=h, decision="reject", reviewer="Me", note="again")
        with self.assertRaises(CurationError):
            agent.run(rid)

    def test_prompts_load_skills(self):
        self.assertIn("Propulsion routing and feedback handling", system_prompt("mpc_supervisor"))
        self.assertIn("observed vs synthetic", system_prompt("orchestrator"))
        db = LVFailureDatabaseAgent(self.repo).system_prompt()
        for heading in ["Shared agent policy", "observed vs synthetic", "Source appraisal",
                        "Curation output contract", "Source-backed LV failure taxonomy"]:
            self.assertIn(heading, db)
        self.assertEqual(db, skill_prompt())
        audit = Path(__file__).resolve().parents[1] / "src/agents/control/skills/evidence_audit.md"
        self.assertTrue(audit.is_file())
        for prompt in [system_prompt("orchestrator"), system_prompt("mpc_supervisor"), db]:
            self.assertNotIn("Evidence audit (for a future", prompt)


if __name__ == "__main__":
    unittest.main()
