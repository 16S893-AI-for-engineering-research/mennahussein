"""Application-loaded role guidance; no implicit Pi skill discovery required."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent

# Skills loaded per role, after shared policy and the role's AGENTS.md.
ROLE_SKILLS = {
    'orchestrator': [ROOT / 'skills' / 'handoff.md', ROOT.parent / 'orchestrator' / 'skills' / 'policy.md'],
    'mpc_supervisor': [ROOT.parent / 'mpc_supervisor' / 'skills' / 'routing.md',
                       ROOT.parent / 'mpc_supervisor' / 'skills' / 'policy.md'],
}


def system_prompt(role):
    if role not in ROLE_SKILLS:
        raise ValueError('Unknown role')
    paths = [ROOT / 'skills' / 'shared.md', ROOT.parent / role / 'AGENTS.md', *ROLE_SKILLS[role]]
    return '\n\n'.join(p.read_text() for p in paths)
