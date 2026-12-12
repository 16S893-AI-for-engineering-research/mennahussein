"""Manual database tool entry point; intentionally no publish/merge action."""
import argparse
import json
from pathlib import Path
import sys

from .tools import DatabaseTools


class EnvironmentModel:
    """Lazy: configuration is read only when the model is actually called."""
    def complete(self, system, payload):
        from ..control.model import OpenAICompatibleModel
        return OpenAICompatibleModel.from_env().complete(system, payload)


def curate(args):
    from ..control.contracts import spec_hash
    from ..control.model import ModelError, parse_object
    from .curation import CurationAgent, CurationError
    agent = CurationAgent(EnvironmentModel(), repository=args.repository,
                          runs_dir=args.runs_dir, timeout=args.timeout)
    try:
        if args.curate_action == "create":
            state = agent.create(parse_object(args.request.read_text()))
        elif args.curate_action == "show":
            state = agent.status(args.run_id)
        elif args.curate_action == "run":
            state = agent.run(args.run_id)
        else:
            state = agent.review(args.run_id, diff_hash=args.diff_hash, decision=args.decision,
                                 reviewer=args.by, note=args.note)
    except (CurationError, ValueError, OSError, ModelError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    if args.curate_action == "show" and not args.events:
        state = {k: v for k, v in state.items() if k != "events"}
    print(json.dumps({**state, "request_hash": spec_hash(state["spec"])}, indent=2))
    if args.curate_action == "run" and state["status"] != "awaiting_review":
        return 2
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", type=Path, help="Default: sibling lv-failure-db")
    parser.add_argument("--timeout", type=float, default=300)
    commands = parser.add_subparsers(dest="action", required=True)
    prepare = commands.add_parser("prepare", help="Copy scripts/data to a new draft workspace")
    prepare.add_argument("workspace", type=Path)
    validate = commands.add_parser("validate", help="Read-only validation of source or draft")
    validate.add_argument("--workspace", type=Path)
    build = commands.add_parser("build", help="Build GCAT data in a prepared draft; may use network")
    build.add_argument("workspace", type=Path)
    build.add_argument("--refresh", action="store_true")
    build.add_argument("--end")
    site = commands.add_parser("site", help="Validate and build a local draft site preview")
    site.add_argument("workspace", type=Path)

    cur = commands.add_parser("curate", help="LLM draft curation from supplied evidence (human-reviewed)")
    cur.add_argument("--runs-dir", type=Path, help="Default: mennahussein/.agent-runs/curation")
    steps = cur.add_subparsers(dest="curate_action", required=True)
    c = steps.add_parser("create", help="Validate a request file and save a draft run; no model call")
    c.add_argument("request", type=Path)
    s = steps.add_parser("show", help="Show run state, diff and validation")
    s.add_argument("run_id")
    s.add_argument("--events", action="store_true", help="Include the full model/tool trace")
    r = steps.add_parser("run", help="Call the configured model (LV_AGENT_*), build and validate the draft")
    r.add_argument("run_id")
    v = steps.add_parser("review", help="Human accept/reject of the exact diff hash; no canonical writes")
    v.add_argument("run_id")
    v.add_argument("--diff-hash", required=True)
    v.add_argument("--decision", choices=["accept", "reject"], required=True)
    v.add_argument("--by", required=True)
    v.add_argument("--note", required=True)

    args = parser.parse_args()
    if args.action == "curate":
        return curate(args)
    tools = DatabaseTools(args.repository, timeout=args.timeout)
    if args.action == "prepare":
        print(tools.prepare_workspace(args.workspace))
        return 0
    if args.action == "validate":
        result = tools.validate_curated(args.workspace)
    elif args.action == "build":
        result = tools.build_database(args.workspace, refresh=args.refresh, end=args.end)
    else:
        result = tools.build_site(args.workspace)
    print(result.stdout, end="")
    if result.stderr:
        print(result.stderr, end="", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
