"""Bounded LLM configuration selection; numerical control is delegated to tools."""
from ..control.contracts import clone, nonempty_string, spec_hash, validate_spec
from ..control.guidance import system_prompt
from ..control.tools import invoke, readiness, verified


class MPCAgent:
    def __init__(self, model, tools):
        self.model = model
        self.tools = dict(tools)

    def run(self, spec, approval, emit):
        s = validate_spec(spec)
        if not approval or approval.get('spec_hash') != spec_hash(s):
            raise ValueError('MPC execution requires hash-bound approval from the host')
        issues = readiness(s, self.tools)
        if issues:
            return {'status': 'blocked', 'reason': '; '.join(issues), 'attempts': 0}
        if self.model is None:
            return {'status': 'blocked', 'reason': 'No JSON model configured', 'attempts': 0}
        menu = {c['id']: c for c in s['approved_configs']}
        feedback = None
        prompt = system_prompt('mpc_supervisor')
        for attempt in range(1, s['max_attempts'] + 1):
            try:
                payload = {'spec': clone(s), 'attempt': attempt,
                           'remaining_attempts': s['max_attempts'] - attempt + 1,
                           'feedback': clone(feedback)}
                emit('model_request', {'role': 'mpc_supervisor', 'system': prompt, 'payload': payload})
                decision = clone(self.model.complete(prompt, clone(payload)))
                emit('model_response', {'role': 'mpc_supervisor', 'response': decision})
                if not isinstance(decision, dict) or not nonempty_string(decision.get('reason')):
                    raise ValueError('Model decision must include a reason')
                action = decision.get('action')
                allowed = {'select': {'action', 'config_id', 'reason'},
                           'ask_human': {'action', 'question', 'reason'},
                           'stop': {'action', 'reason'}}
                if not isinstance(action, str) or action not in allowed or set(decision) != allowed[action]:
                    raise ValueError('Invalid model decision shape; no spec overrides are permitted')
                if action == 'ask_human':
                    if not nonempty_string(decision['question']):
                        raise ValueError('ask_human requires a concrete question')
                    return {'status': 'awaiting_human', 'reason': decision['reason'],
                            'question': decision['question'], 'attempts': attempt}
                if action == 'stop':
                    return {'status': 'awaiting_human', 'reason': decision['reason'], 'attempts': attempt}
                cid = decision['config_id']
                if not isinstance(cid, str) or cid not in menu:
                    raise ValueError('Model selected a configuration outside the approved menu')
                common = {'spec': clone(s), 'config': clone(menu[cid])}
                if s['propulsion_input']['kind'] == 'engine_state':
                    propulsion = invoke(self.tools, 'engine_model',
                                        {'spec': clone(s), 'input': s['propulsion_input']['values']}, emit)
                else:
                    propulsion = clone(s['propulsion_input'])
                solve_input = {**common, 'propulsion': propulsion}
                solution = invoke(self.tools, 'mpc_solve', solve_input, emit)
                if solution.get('status') != 'solved':
                    feedback = {'solver_status': solution.get('status', 'missing'),
                                'reason': 'Solver did not return solved; no trajectory accepted'}
                    emit('attempt_failed', {'attempt': attempt, 'feedback': feedback})
                    continue
                trajectory = invoke(self.tools, 'trajectory_model',
                                    {**solve_input, 'solution': solution}, emit)
                report = invoke(self.tools, 'verify',
                                {**solve_input, 'solution': solution, 'trajectory': trajectory}, emit)
                passed = verified(s, report)
                emit('verification', {'attempt': attempt, 'passed': passed, 'report': report})
                if passed:
                    return {'status': 'awaiting_review', 'reason': 'All approved numerical checks passed',
                            'attempts': attempt, 'config_id': cid, 'verification': report,
                            'solution': solution, 'trajectory': trajectory}
                feedback = clone(report)
            except Exception as exc:
                # Fail closed on provider, protocol, or tool errors. No invented evidence.
                emit('execution_error', {'attempt': attempt, 'type': type(exc).__name__, 'message': str(exc)})
                return {'status': 'awaiting_human', 'reason': f'{type(exc).__name__}: {exc}',
                        'attempts': attempt}
        return {'status': 'awaiting_human', 'reason': 'Approved attempt budget exhausted',
                'attempts': s['max_attempts'], 'last_feedback': feedback}
