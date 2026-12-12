"""Explicit tool boundary. No placeholder tools are registered automatically."""
from dataclasses import dataclass
from typing import Callable
from .contracts import clone, required_tools


@dataclass(frozen=True)
class Tool:
    version: str
    execute: Callable[[dict], dict]


def readiness(spec, tools):
    issues = []
    for name in required_tools(spec):
        tool = tools.get(name)
        if not isinstance(tool, Tool) or not callable(tool.execute):
            issues.append(f'{name}: not implemented/registered')
        elif tool.version != spec['tool_versions'][name]:
            issues.append(f'{name}: version does not match approved spec')
    return issues


def invoke(tools, name, payload, emit):
    emit('tool_call', {'tool': name, 'payload': clone(payload)})
    try:
        output = clone(tools[name].execute(clone(payload)))
        if not isinstance(output, dict) or not output:
            raise ValueError(f'{name} returned no structured evidence')
    except Exception as exc:
        emit('tool_error', {'tool': name, 'error_type': type(exc).__name__, 'message': str(exc)})
        raise
    emit('tool_result', {'tool': name, 'output': output})
    return output


def verified(spec, report):
    checks = report.get('checks')
    if (not isinstance(checks, dict) or set(checks) != set(spec['verification_checks']) or
            any(type(passed) is not bool for passed in checks.values())):
        raise ValueError('Verifier must return every approved check exactly once as a JSON boolean')
    return all(checks.values())
