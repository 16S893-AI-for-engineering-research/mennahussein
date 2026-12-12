"""CLI for the human-gated control agents. Run --help from any directory."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.agents.control.contracts import spec_hash
from src.agents.control.model import OpenAICompatibleModel, ModelError, parse_object
from src.agents.orchestrator.agent import Orchestrator


class EnvironmentModel:
    """Lazy configuration: missing tools block before any network/model access."""
    def complete(self, system, payload):
        return OpenAICompatibleModel.from_env().complete(system, payload)


def main(argv=None):
    parser = argparse.ArgumentParser(description='Orchestrator + MPC agents with simple-v1 physics tools registered.')
    parser.add_argument('--runs-dir', type=Path, default=ROOT / '.agent-runs')
    sub = parser.add_subparsers(dest='command', required=True)
    create = sub.add_parser('create', help='Validate a spec and save a draft; no model/network call')
    create.add_argument('spec', type=Path)
    for cmd, help_text in [('show', 'Display full spec, state and trace'),
                           ('plan', 'Ask the configured LLM for planning advice; does not approve'),
                           ('run', 'Execute once after approval; missing tools return blocked')]:
        p = sub.add_parser(cmd, help=help_text)
        p.add_argument('run_id')
    approve = sub.add_parser('approve', help='Human-only approval of the exact displayed spec hash')
    approve.add_argument('run_id')
    approve.add_argument('--spec-hash', required=True)
    approve.add_argument('--by', required=True, help='Human approver name (local attestation, not authentication)')
    approve.add_argument('--note', required=True, help='What you reviewed, including assumptions and plan risks')
    review = sub.add_parser('review', help='Human accept/reject of a numerically checked candidate')
    review.add_argument('run_id')
    review.add_argument('--decision', choices=['accept', 'reject'], required=True)
    review.add_argument('--by', required=True)
    review.add_argument('--note', required=True)
    args = parser.parse_args(argv)
    # Explicit trusted registry (simple-v1). Specs pinning other tool versions
    # block before any model call. The LLM cannot load modules or run commands.
    from src.agents.mpc_supervisor.tools.registry import build_registry
    o = Orchestrator(args.runs_dir, model=EnvironmentModel(), tools=build_registry())
    try:
        if args.command == 'create':
            state = o.create(parse_object(args.spec.read_text()))
        elif args.command == 'show':
            state = o.status(args.run_id)
        elif args.command == 'plan':
            state = o.plan(args.run_id)
        elif args.command == 'approve':
            state = o.approve(args.run_id, expected_hash=args.spec_hash,
                              approver=args.by, note=args.note)
        elif args.command == 'run':
            state = o.run(args.run_id)
        else:
            state = o.review(args.run_id, decision=args.decision, reviewer=args.by, note=args.note)
        print(json.dumps({**state, 'current_spec_hash': spec_hash(state['spec'])}, indent=2, allow_nan=False))
        if args.command == 'run' and state['status'] in {'blocked', 'awaiting_human'}:
            return 2
        return 0
    except (ValueError, OSError, ModelError) as exc:
        print(f'Error: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
