"""Human-gated run coordinator with optional LLM planning and MPC delegation."""
from ..control.contracts import clone, nonempty_string, spec_hash, validate_spec
from ..control.guidance import system_prompt
from ..control.store import RunStore, now
from ..control.tools import readiness
from ..mpc_supervisor.agent import MPCAgent


class Orchestrator:
    def __init__(self, run_root, model=None, tools=None, mpc_model=None):
        self.store = RunStore(run_root)
        self.model = model
        self.mpc_model = mpc_model if mpc_model is not None else model
        self.tools = dict(tools or {})

    def create(self, spec):
        state = self.store.create(validate_spec(spec))
        self.store.event(state, 'created', {'spec_hash': spec_hash(state['spec'])})
        return clone(state)

    def status(self, run_id):
        return self.store.load(run_id)

    def plan(self, run_id):
        """LLM advice only: never edits the spec or grants approval."""
        with self.store.locked(run_id) as state:
            if state['status'] != 'draft':
                raise ValueError('Planning requires a draft; changed scope needs a new run')
            if self.model is None:
                raise ValueError('No JSON model configured')
            s = validate_spec(state['spec'])
            prompt = system_prompt('orchestrator')
            payload = {'spec': s, 'tool_readiness': readiness(s, self.tools)}
            self.store.event(state, 'model_request', {'role': 'orchestrator', 'system': prompt, 'payload': payload})
            try:
                result = clone(self.model.complete(prompt, clone(payload)))
                self.store.event(state, 'model_response', {'role': 'orchestrator', 'response': result})
                if (not isinstance(result, dict) or set(result) != {'summary', 'risks'} or
                        not nonempty_string(result['summary']) or not isinstance(result['risks'], list) or
                        not all(nonempty_string(r) for r in result['risks'])):
                    raise ValueError('Planner must return only summary and risks')
            except Exception as exc:
                self.store.event(state, 'planning_error', {'type': type(exc).__name__, 'message': str(exc)})
                raise
            state['plan'] = result
            self.store.save(state)
            return clone(state)

    def approve(self, run_id, *, expected_hash, approver, note):
        """Human-only host action; never exposed as an LLM tool.

        This records user attestation, not authenticated identity. The caller must
        review the exact spec/hash and any plan risks before invoking it.
        """
        with self.store.locked(run_id) as state:
            if state['status'] != 'draft':
                raise ValueError('Only a draft can be approved; use a new run for revisions')
            s = validate_spec(state['spec'])
            if expected_hash != spec_hash(s):
                raise ValueError('Spec hash mismatch: review the current spec before approval')
            if not nonempty_string(approver) or not nonempty_string(note):
                raise ValueError('Human approver and review note are required')
            state['approval'] = {'spec_hash': expected_hash, 'approver': approver,
                                 'note': note, 'at': now()}
            state['status'] = 'approved'
            self.store.event(state, 'human_approval', state['approval'])
            return clone(state)

    def run(self, run_id):
        with self.store.locked(run_id) as state:
            if state['status'] != 'approved':
                raise ValueError('Execution requires approval and can occur only once per run')
            s = validate_spec(state['spec'])
            if not state['approval'] or state['approval']['spec_hash'] != spec_hash(s):
                raise ValueError('Approved spec changed; create and approve a new run')
            state['status'] = 'running'
            self.store.event(state, 'execution_started', {'spec_hash': spec_hash(s)})
            def emit(event, data):
                self.store.event(state, event, data)
            try:
                report = MPCAgent(self.mpc_model, self.tools).run(s, state['approval'], emit)
            except Exception as exc:
                report = {'status': 'awaiting_human', 'reason': f'{type(exc).__name__}: {exc}', 'attempts': 0}
            state['report'] = report
            state['status'] = report['status']
            self.store.event(state, 'execution_finished', {'status': state['status'], 'reason': report['reason']})
            return clone(state)

    def review(self, run_id, *, decision, reviewer, note):
        with self.store.locked(run_id) as state:
            if state['status'] != 'awaiting_review':
                raise ValueError('Only numerically checked candidates may enter final review')
            if decision not in {'accept', 'reject'} or not nonempty_string(reviewer) or not nonempty_string(note):
                raise ValueError('Review requires accept/reject, human reviewer and note')
            if state['approval']['spec_hash'] != spec_hash(validate_spec(state['spec'])):
                raise ValueError('Spec changed after execution; review refused')
            state['review'] = {'decision': decision, 'reviewer': reviewer, 'note': note, 'at': now()}
            state['status'] = 'accepted' if decision == 'accept' else 'rejected'
            self.store.event(state, 'human_review', state['review'])
            return clone(state)
