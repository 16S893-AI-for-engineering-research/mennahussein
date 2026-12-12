"""Control-workflow tests use explicit doubles, not simulated physics.
Exact comparisons test discrete authorization/dispatch rules; no numerical tolerance
is appropriate here. These tests cannot establish flight dynamics or MPC validity.
"""
import copy
import json
from pathlib import Path
import tempfile
import unittest

from src.agents.control.contracts import SpecError, validate_spec, spec_hash
from src.agents.control.tools import Tool
from src.agents.orchestrator.agent import Orchestrator
from src.agents.mpc_supervisor.agent import MPCAgent


def spec(kind='engine_state', attempts=2):
    return {
        'schema_version': 1, 'objective': 'Synthetic workflow test; not flight data',
        'initial_state': {'altitude_m': 0.0, 'velocity_m_s': 0.0},
        'propulsion_input': {'kind': kind, 'values': {'synthetic': True}},
        'target': {'altitude_m': 100.0},
        'model': {'id': 'TEST-DOUBLE', 'version': 'test-only', 'dt_s': 1.0},
        'hard_constraints': {'throttle_max': 1.0},
        'approved_configs': [
            {'id': 'nominal', 'horizon_steps': 10, 'weights': {'tracking': 1.0}},
            {'id': 'recovery', 'horizon_steps': 20, 'weights': {'tracking': 2.0}}],
        'verification_checks': ['finite_trajectory', 'actuator_limits'],
        'tool_versions': {n: 'test-only' for n in
                          ['engine_model', 'mpc_solve', 'trajectory_model', 'verify']},
        'max_attempts': attempts,
    }


class ScriptedModel:
    """Deterministic test double; NEVER presented as an LLM response."""
    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []

    def complete(self, system, payload):
        self.calls.append((system, copy.deepcopy(payload)))
        if not self.responses:
            raise AssertionError('unexpected model call')
        return copy.deepcopy(self.responses.pop(0))


def choose(config='nominal'):
    return {'action': 'select', 'config_id': config, 'reason': 'test-only choice'}


def tool_doubles(passes=True):
    calls = []
    def wrap(name, result):
        def execute(payload):
            calls.append((name, copy.deepcopy(payload)))
            return copy.deepcopy(result)
        return Tool('test-only', execute)
    tools = {
        'engine_model': wrap('engine_model', {'test_only': True, 'capability': 1}),
        'mpc_solve': wrap('mpc_solve', {'status': 'solved', 'test_only': True, 'controls': [0]}),
        'trajectory_model': wrap('trajectory_model', {'test_only': True, 'states': [0]}),
        'verify': wrap('verify', {'checks': {'finite_trajectory': True, 'actuator_limits': passes},
                                'notes': 'TEST DOUBLE: no physics checked'}),
    }
    return tools, calls


class AgentTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def workflow(self, model=None, tools=None, source=None):
        o = Orchestrator(self.root, model=model, tools=tools or {})
        r = o.create(source or spec())
        return o, r['run_id']

    def approved(self, o, run_id):
        r = o.status(run_id)
        return o.approve(run_id, expected_hash=spec_hash(r['spec']),
                         approver='human-test', note='Reviewed test-only spec')

    def test_draft_cannot_run_or_call_model(self):
        model = ScriptedModel(choose())
        tools, calls = tool_doubles()
        o, rid = self.workflow(model, tools)
        with self.assertRaises(ValueError):
            o.run(rid)
        self.assertEqual(model.calls, [])
        self.assertEqual(calls, [])

    def test_wrong_approval_hash_and_blank_identity_rejected(self):
        o, rid = self.workflow()
        for digest, name in [('wrong', 'human'), (spec_hash(o.status(rid)['spec']), '')]:
            with self.assertRaises(ValueError):
                o.approve(rid, expected_hash=digest, approver=name, note='reviewed')
        self.assertEqual(o.status(rid)['status'], 'draft')

    def test_changed_spec_after_approval_cannot_run(self):
        o, rid = self.workflow()
        self.approved(o, rid)
        path = self.root / rid / 'run.json'
        state = json.loads(path.read_text())
        state['spec']['hard_constraints']['throttle_max'] = 2
        path.write_text(json.dumps(state))
        with self.assertRaises(ValueError):
            o.run(rid)

    def test_missing_tools_blocks_without_model_call(self):
        model = ScriptedModel(choose())
        o, rid = self.workflow(model)
        self.approved(o, rid)
        result = o.run(rid)
        self.assertEqual(result['status'], 'blocked')
        self.assertIn('engine_model', result['report']['reason'])
        self.assertEqual(model.calls, [])

    def test_tool_version_mismatch_blocks(self):
        tools, calls = tool_doubles()
        tools['verify'] = Tool('wrong-version', tools['verify'].execute)
        o, rid = self.workflow(ScriptedModel(choose()), tools)
        self.approved(o, rid)
        self.assertEqual(o.run(rid)['status'], 'blocked')
        self.assertEqual(calls, [])

    def test_success_needs_human_review_and_persists(self):
        tools, calls = tool_doubles()
        o, rid = self.workflow(ScriptedModel(choose()), tools)
        self.approved(o, rid)
        r = o.run(rid)
        self.assertEqual(r['status'], 'awaiting_review')
        self.assertEqual([n for n, _ in calls],
                         ['engine_model', 'mpc_solve', 'trajectory_model', 'verify'])
        self.assertTrue(any(e['event'] == 'tool_result' for e in r['events']))
        with self.assertRaises(ValueError):
            o.run(rid)
        reloaded = Orchestrator(self.root)
        r = reloaded.review(rid, decision='accept', reviewer='human-test', note='Test only')
        self.assertEqual(r['status'], 'accepted')
        self.assertEqual(r['review']['reviewer'], 'human-test')

    def test_thrust_profile_bypasses_engine(self):
        tools, calls = tool_doubles()
        del tools['engine_model']
        s = spec('thrust_profile')
        del s['tool_versions']['engine_model']
        o, rid = self.workflow(ScriptedModel(choose()), tools, s)
        self.approved(o, rid)
        self.assertEqual(o.run(rid)['status'], 'awaiting_review')
        self.assertNotIn('engine_model', [n for n, _ in calls])

    def test_hallucinated_configuration_does_not_call_tools(self):
        tools, calls = tool_doubles()
        o, rid = self.workflow(ScriptedModel(choose('invented')), tools)
        self.approved(o, rid)
        self.assertEqual(o.run(rid)['status'], 'awaiting_human')
        self.assertEqual(calls, [])

    def test_model_cannot_override_constraints(self):
        tools, calls = tool_doubles()
        answer = choose()
        answer['hard_constraints'] = {'throttle_max': 999}
        o, rid = self.workflow(ScriptedModel(answer), tools)
        self.approved(o, rid)
        self.assertEqual(o.run(rid)['status'], 'awaiting_human')
        self.assertEqual(calls, [])

    def test_budget_exhaustion_and_feedback(self):
        tools, calls = tool_doubles(False)
        model = ScriptedModel(choose(), choose('recovery'))
        o, rid = self.workflow(model, tools)
        self.approved(o, rid)
        self.assertEqual(o.run(rid)['status'], 'awaiting_human')
        self.assertEqual(len(model.calls), 2)
        self.assertFalse(model.calls[1][1]['feedback']['checks']['actuator_limits'])
        self.assertEqual(sum(n == 'mpc_solve' for n, _ in calls), 2)

    def test_escalation_asks_human_without_tools(self):
        tools, calls = tool_doubles()
        model = ScriptedModel({'action': 'ask_human', 'question': 'Which target?', 'reason': 'Ambiguous'})
        o, rid = self.workflow(model, tools)
        self.approved(o, rid)
        self.assertEqual(o.run(rid)['status'], 'awaiting_human')
        self.assertEqual(calls, [])

    def test_incomplete_verification_never_passes(self):
        tools, _ = tool_doubles()
        tools['verify'] = Tool('test-only', lambda p: {'checks': {}})
        o, rid = self.workflow(ScriptedModel(choose()), tools)
        self.approved(o, rid)
        self.assertEqual(o.run(rid)['status'], 'awaiting_human')

    def test_tool_exception_is_recorded_not_success(self):
        tools, _ = tool_doubles()
        def fail(payload):
            raise TimeoutError('test timeout')
        tools['mpc_solve'] = Tool('test-only', fail)
        o, rid = self.workflow(ScriptedModel(choose()), tools)
        self.approved(o, rid)
        r = o.run(rid)
        self.assertEqual(r['status'], 'awaiting_human')
        self.assertIn('test timeout', r['report']['reason'])

    def test_tool_cannot_mutate_approved_spec(self):
        tools, _ = tool_doubles()
        def mutate(payload):
            payload['spec']['hard_constraints']['throttle_max'] = 999
            return {'status': 'solved', 'controls': [0]}
        tools['mpc_solve'] = Tool('test-only', mutate)
        o, rid = self.workflow(ScriptedModel(choose()), tools)
        self.approved(o, rid)
        r = o.run(rid)
        self.assertEqual(r['spec']['hard_constraints']['throttle_max'], 1.0)

    def test_orchestrator_plan_is_advice_not_approval(self):
        model = ScriptedModel({'summary': 'Review assumptions first', 'risks': ['Tools not built']})
        o, rid = self.workflow(model)
        r = o.plan(rid)
        self.assertEqual(r['status'], 'draft')
        self.assertIsNone(r['approval'])
        self.assertEqual(r['plan']['risks'], ['Tools not built'])

    def test_review_cannot_accept_unexecuted_or_failed_run(self):
        o, rid = self.workflow()
        with self.assertRaises(ValueError):
            o.review(rid, decision='accept', reviewer='human', note='no evidence')

    def test_failed_solver_skips_trajectory_and_stops_at_budget(self):
        tools, calls = tool_doubles()
        tools['mpc_solve'] = Tool('test-only', lambda p: {'status': 'infeasible'})
        o, rid = self.workflow(ScriptedModel(choose()), tools, spec(attempts=1))
        self.approved(o, rid)
        r = o.run(rid)
        self.assertEqual(r['status'], 'awaiting_human')
        self.assertEqual(r['report']['attempts'], 1)
        self.assertNotIn('trajectory_model', [n for n, _ in calls])
        self.assertNotIn('verify', [n for n, _ in calls])

    def test_truthy_nonboolean_verification_is_not_accepted(self):
        tools, _ = tool_doubles()
        tools['verify'] = Tool('test-only', lambda p: {'checks': {
            'finite_trajectory': 'true', 'actuator_limits': True}})
        o, rid = self.workflow(ScriptedModel(choose()), tools)
        self.approved(o, rid)
        self.assertEqual(o.run(rid)['status'], 'awaiting_human')

    def test_provider_failure_is_recorded(self):
        class BrokenModel:
            def complete(self, system, payload):
                raise TimeoutError('provider unavailable')
        tools, calls = tool_doubles()
        o, rid = self.workflow(BrokenModel(), tools)
        self.approved(o, rid)
        r = o.run(rid)
        self.assertEqual(r['status'], 'awaiting_human')
        self.assertIn('provider unavailable', r['report']['reason'])
        self.assertEqual(calls, [])

    def test_locked_run_cannot_be_approved_or_executed(self):
        o, rid = self.workflow()
        with o.store.locked(rid):
            with self.assertRaises(ValueError):
                self.approved(o, rid)
        self.approved(o, rid)
        with o.store.locked(rid):
            with self.assertRaises(ValueError):
                o.run(rid)
        self.assertEqual(o.status(rid)['status'], 'approved')

    def test_interrupted_running_state_is_not_replayed(self):
        o, rid = self.workflow()
        self.approved(o, rid)
        state = o.status(rid)
        state['status'] = 'running'
        o.store.save(state)
        with self.assertRaises(ValueError):
            o.run(rid)

    def test_paths_restricted_to_run_ids(self):
        o = Orchestrator(self.root)
        with self.assertRaises(ValueError):
            o.status('../outside')

    def test_spec_rejects_nonfinite_values_duplicate_ids_and_bad_budget(self):
        for field, value in [('max_attempts', 0), ('max_attempts', True),
                             ('initial_state', {'x': float('nan')})]:
            s = spec(); s[field] = value
            with self.assertRaises(SpecError):
                validate_spec(s)
        s = spec(); s['approved_configs'][1]['id'] = 'nominal'
        with self.assertRaises(SpecError):
            validate_spec(s)


if __name__ == '__main__':
    unittest.main()
