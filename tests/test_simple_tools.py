"""simple-v1 tool tests: analytic checks, verifier independence, sampler and end-to-end.

Numerical tolerances are stated per test. These tests check the code against
the simple model's own equations; they do not validate the model physically.
"""
import copy
import csv
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from src.agents.control.contracts import spec_hash, validate_spec
from src.agents.mpc_supervisor.tools.registry import build_registry
from src.agents.mpc_supervisor.tools.doe.failure_cases import sample, load_cases
from src.agents.orchestrator import Orchestrator

ROOT = Path(__file__).resolve().parents[1]
SPEC = json.loads((ROOT / "examples/control_agents/simple_v1_spec.json").read_text())
R = build_registry()


def spec(**changes):
    s = copy.deepcopy(SPEC)
    for path, value in changes.items():
        obj = s
        keys = path.split("__")
        for k in keys[:-1]:
            obj = obj[k]
        obj[keys[-1]] = value
    return validate_spec(s)


def chain(s, cfg=None):
    cfg = cfg or s["approved_configs"][0]
    if s["propulsion_input"]["kind"] == "engine_state":
        prop = R["engine_model"].execute({"spec": s, "input": s["propulsion_input"]["values"]})
    else:
        prop = s["propulsion_input"]
    sol = R["mpc_solve"].execute({"spec": s, "config": cfg, "propulsion": prop})
    base = {"spec": s, "config": cfg, "propulsion": prop, "solution": sol}
    tr = R["trajectory_model"].execute(base)
    return prop, sol, tr, R["verify"].execute({**base, "trajectory": tr})


class Scripted:
    def __init__(self, *responses):
        self.responses = list(responses)

    def complete(self, system, payload):
        return copy.deepcopy(self.responses.pop(0))


class EngineTests(unittest.TestCase):
    def test_step_loss_and_mass_flow(self):
        out = R["engine_model"].execute({"spec": spec(), "input": SPEC["propulsion_input"]["values"]})
        self.assertEqual([s["t_start_s"] for s in out["segments"]], [0.0, 20.0])
        self.assertAlmostEqual(out["segments"][1]["max_thrust_N"], 140000.0, places=9)
        self.assertAlmostEqual(out["max_mass_flow_kg_s"][0], 200000 / (280 * 9.80665), places=9)

    def test_rejects_non_synthetic_or_out_of_range(self):
        for k, v in [("label", "observed"), ("residual_thrust_fraction", 1.5), ("isp_s", float("inf"))]:
            vals = dict(SPEC["propulsion_input"]["values"], **{k: v})
            with self.subTest(k=k), self.assertRaises(ValueError):
                R["engine_model"].execute({"spec": spec(), "input": vals})


class TrajectoryTests(unittest.TestCase):
    def test_vacuum_coast_matches_closed_form(self):
        # u=0, no drag: h = v0 t - g t^2/2 exactly (RK4 is exact for quadratics).
        s = spec(model__cd_a_m2=0.0, initial_state__vertical_velocity_m_s=300.0,
                 initial_state__altitude_m=100.0)
        prop = R["engine_model"].execute({"spec": s, "input": s["propulsion_input"]["values"]})
        tr = R["trajectory_model"].execute({"spec": s, "propulsion": prop, "solution": {"throttle": [0.0] * 60}})
        for t, h in zip(tr["t_s"], tr["altitude_m"]):
            self.assertAlmostEqual(h, 100 + 300 * t - 0.5 * 9.81 * t * t, delta=1e-6)
        self.assertEqual(tr["mass_kg"][-1], 10000.0)

    def test_constant_thrust_matches_rocket_equation(self):
        # Full throttle, no drag, no failure: v(t) = -g t + Isp g0 ln(m0/m(t)); tolerance 1e-4 m/s.
        vals = dict(SPEC["propulsion_input"]["values"], residual_thrust_fraction=1.0)
        s = spec(model__cd_a_m2=0.0, propulsion_input__values=vals)
        prop = R["engine_model"].execute({"spec": s, "input": vals})
        tr = R["trajectory_model"].execute({"spec": s, "propulsion": prop, "solution": {"throttle": [1.0] * 60}})
        mdot = 200000 / (280 * 9.80665)
        for t, v, m in zip(tr["t_s"], tr["vertical_velocity_m_s"], tr["mass_kg"]):
            self.assertAlmostEqual(m, 10000 - mdot * t, delta=1e-6)
            self.assertAlmostEqual(v, -9.81 * t + 280 * 9.80665 * math.log(10000 / m), delta=1e-4)

    def test_wrong_throttle_length_rejected(self):
        with self.assertRaises(ValueError):
            R["trajectory_model"].execute({"spec": spec(), "propulsion": {"kind": "engine_capability"},
                                           "solution": {"throttle": [0.5]}})


class SolverVerifierTests(unittest.TestCase):
    def test_example_passes_all_checks(self):
        _, sol, _, rep = chain(spec())
        self.assertEqual(sol["status"], "solved")
        self.assertTrue(all(rep["checks"].values()), rep)
        self.assertLess(rep["evidence"]["dynamics"]["max_abs_error"]["altitude_m"], 1e-3)

    def test_severe_failure_fails_verification(self):
        vals = dict(SPEC["propulsion_input"]["values"], residual_thrust_fraction=0.3)
        _, sol, _, rep = chain(spec(propulsion_input__values=vals))
        self.assertEqual(sol["status"], "infeasible")
        self.assertFalse(rep["checks"]["state_constraints"])
        self.assertFalse(rep["checks"]["target_reached"])

    def test_verifier_detects_tampered_trajectory(self):
        s = spec()
        prop, sol, tr, _ = chain(s)
        bad = copy.deepcopy(tr)
        bad["altitude_m"][30] += 20.0
        rep = R["verify"].execute({"spec": s, "propulsion": prop, "solution": sol, "trajectory": bad})
        self.assertFalse(rep["checks"]["dynamics_consistency"])
        over = copy.deepcopy(sol)
        over["throttle"][5] = 1.2
        rep = R["verify"].execute({"spec": s, "propulsion": prop, "solution": over, "trajectory": tr})
        self.assertFalse(rep["checks"]["actuator_limits"])
        nan = copy.deepcopy(tr)
        nan["vertical_velocity_m_s"][3] = float("nan")
        rep = R["verify"].execute({"spec": s, "propulsion": prop, "solution": sol, "trajectory": nan})
        self.assertFalse(rep["checks"]["finite_trajectory"])

    def test_verifier_returns_exactly_requested_checks_and_rejects_unknown(self):
        s = spec(verification_checks=["target_reached", "finite_trajectory"])
        _, _, _, rep = chain(s)
        self.assertEqual(set(rep["checks"]), {"target_reached", "finite_trajectory"})
        with self.assertRaises(ValueError):
            chain(spec(verification_checks=["flight_safe"]))

    def test_thrust_profile_input(self):
        profile = {"label": "synthetic", "time_s": [0.0, 20.0, 60.0],
                   "thrust_N": [200000.0, 140000.0, 140000.0], "isp_s": 280.0}
        s = spec(propulsion_input={"kind": "thrust_profile", "values": profile},
                 tool_versions={k: "simple-v1" for k in ["mpc_solve", "trajectory_model", "verify"]})
        _, sol, _, rep = chain(s)
        self.assertEqual(sol["status"], "solved")
        self.assertTrue(rep["checks"]["dynamics_consistency"], rep["evidence"]["dynamics"])

    def test_spec_schema_enforced(self):
        for bad in [{"model__version": "v2"}, {"hard_constraints__throttle_max": 1.5},
                    {"model__t_final_s": 60.5}]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                chain(spec(**bad))


class EndToEndTests(unittest.TestCase):
    def test_orchestrator_runs_to_review_and_retries_after_failed_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            model = Scripted({"action": "select", "config_id": "longer-horizon", "reason": "test"},
                             {"action": "select", "config_id": "tracking", "reason": "test"})
            o = Orchestrator(tmp, model=model, tools=R)
            s = spec()
            run = o.create(s)
            o.approve(run["run_id"], expected_hash=spec_hash(s), approver="test", note="synthetic")
            state = o.run(run["run_id"])
            self.assertEqual(state["status"], "awaiting_review", state["report"]["reason"])
            self.assertEqual(state["report"]["attempts"], 2)
            self.assertEqual(state["report"]["config_id"], "tracking")


class SamplerTests(unittest.TestCase):
    def setUp(self):
        self.cases = [{"case_id": f"C{i}", "launch_date": "2020-01-01", "vehicle": "V", "event_type": "failure",
                       "gcat_failcode_raw": "S1P", "subsystem": "Propulsion" if i % 2 else "GNC",
                       "phase": "Stage 1", "review_status": "draft"} for i in range(10)]
        self.cfg = {"schema_version": 1, "seed": 7, "n_samples": 5, "max_per_case": 1,
                    "filters": {"subsystem": ["Propulsion"]},
                    "parameters": {"failure_onset_s": [5.0, 40.0], "residual_thrust_fraction": [0.2, 0.9]},
                    "base_spec": "unused"}

    def test_seeded_lhs_filters_and_labels(self):
        a, specs = sample(self.cfg, SPEC, self.cases)
        b, _ = sample(self.cfg, SPEC, self.cases)
        self.assertEqual(a, b)
        self.assertEqual(len(specs), 5)
        self.assertEqual(a["matching_cases"], 5)
        ids = [r["observed"]["case_id"] for r in a["samples"]]
        self.assertEqual(len(set(ids)), 5)
        self.assertTrue(all(r["curated"]["subsystem"] == "Propulsion" for r in a["samples"]))
        onsets = sorted(r["synthetic"]["failure_onset_s"] for r in a["samples"])
        # LHS: exactly one draw per equal-width stratum of the onset range.
        self.assertEqual([int((x - 5) // 7) for x in onsets], [0, 1, 2, 3, 4])
        for (_, sp), row in zip(specs, a["samples"]):
            self.assertEqual(spec_hash(validate_spec(sp)), row["spec_hash"])
            self.assertIn("SYNTHETIC", sp["objective"])

    def test_bad_config_rejected(self):
        for change in [{"n_samples": 50}, {"filters": {"subsystem": ["Nope"]}},
                       {"parameters": {"failure_onset_s": [5.0, 400.0], "residual_thrust_fraction": [0.2, 0.9]}}]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                sample({**self.cfg, **change}, SPEC, self.cases)

    def test_cli_against_real_database_if_present(self):
        repo = ROOT.parent / "lv-failure-db"
        if not (repo / "data/curated/failure_classifications.csv").is_file():
            self.skipTest("sibling lv-failure-db not present")
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "doe"
            r = subprocess.run([sys.executable, str(ROOT / "scripts/sample_failure_cases.py"),
                                str(ROOT / "examples/doe/failure_sampler.json"), str(out)],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            cs = json.loads((out / "case_set.json").read_text())
            self.assertEqual(len(list((out / "specs").glob("*.json"))), cs["config"]["n_samples"])
            self.assertTrue(load_cases(repo))


if __name__ == "__main__":
    unittest.main()
