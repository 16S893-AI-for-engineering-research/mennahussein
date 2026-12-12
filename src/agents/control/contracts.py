"""Strict JSON workflow contracts; physics-specific validation belongs to tools."""
import hashlib
import json
import re


class SpecError(ValueError):
    pass


def clone(value):
    """Detach caller-owned objects and reject NaN/Infinity or non-JSON values."""
    return json.loads(json.dumps(value, allow_nan=False))


def spec_hash(spec):
    raw = json.dumps(spec, sort_keys=True, separators=(',', ':'), allow_nan=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def nonempty_string(value):
    return isinstance(value, str) and bool(value.strip())


def required_tools(spec):
    names = ['mpc_solve', 'trajectory_model', 'verify']
    if spec['propulsion_input']['kind'] == 'engine_state':
        names.insert(0, 'engine_model')
    return names


def validate_spec(value):
    try:
        s = clone(value)
    except (ValueError, TypeError) as exc:
        raise SpecError('Spec must contain finite JSON values') from exc
    expected = {'schema_version', 'objective', 'initial_state', 'propulsion_input', 'target',
                'model', 'hard_constraints', 'approved_configs', 'verification_checks',
                'tool_versions', 'max_attempts'}
    if not isinstance(s, dict) or set(s) != expected:
        raise SpecError('Spec must have exactly these keys: ' + ', '.join(sorted(expected)))
    if type(s['schema_version']) is not int or s['schema_version'] != 1:
        raise SpecError('schema_version must be 1')
    if not nonempty_string(s['objective']):
        raise SpecError('objective is required')
    for key in ['initial_state', 'target', 'model', 'hard_constraints']:
        if not isinstance(s[key], dict) or not s[key]:
            raise SpecError(f'{key} must be a nonempty object')
    p = s['propulsion_input']
    if (not isinstance(p, dict) or set(p) != {'kind', 'values'} or
            p['kind'] not in ['engine_state', 'thrust_profile'] or
            not isinstance(p['values'], dict) or not p['values']):
        raise SpecError('propulsion_input needs kind engine_state/thrust_profile and nonempty values')
    n = s['max_attempts']
    if type(n) is not int or not 1 <= n <= 20:
        raise SpecError('max_attempts must be an integer from 1 to 20 (total attempts, not retries)')
    configs = s['approved_configs']
    if not isinstance(configs, list) or not 1 <= len(configs) <= 100:
        raise SpecError('approved_configs must contain 1 to 100 configurations')
    ids = set()
    for config in configs:
        if not isinstance(config, dict) or set(config) != {'id', 'horizon_steps', 'weights'}:
            raise SpecError('Each config needs exactly id, horizon_steps, weights')
        cid = config['id']
        if not isinstance(cid, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', cid) or cid in ids:
            raise SpecError('Config IDs must be unique short identifiers')
        ids.add(cid)
        if type(config['horizon_steps']) is not int or not 1 <= config['horizon_steps'] <= 10000:
            raise SpecError('horizon_steps must be an integer from 1 to 10000')
        weights = config['weights']
        if (not isinstance(weights, dict) or not weights or
                any(not nonempty_string(k) or type(v) not in (int, float) or v < 0
                    for k, v in weights.items()) or not any(v > 0 for v in weights.values())):
            raise SpecError('weights must be nonnegative numbers with at least one positive weight')
    checks = s['verification_checks']
    if (not isinstance(checks, list) or not checks or
            not all(nonempty_string(k) for k in checks) or len(set(checks)) != len(checks)):
        raise SpecError('verification_checks must list unique nonempty check names')
    versions = s['tool_versions']
    if (not isinstance(versions, dict) or
            set(versions) - {'engine_model', 'mpc_solve', 'trajectory_model', 'verify'} or
            any(k not in versions for k in required_tools(s)) or
            not all(nonempty_string(v) for v in versions.values())):
        raise SpecError('tool_versions must pin every required tool')
    return s
