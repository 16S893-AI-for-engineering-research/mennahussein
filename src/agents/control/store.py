"""Local run store: atomic snapshots and exclusive per-run writer locks.
Not an authorization system against another process with filesystem access.
Interrupted runs remain 'running' and are never automatically replayed.
"""
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import tempfile
from uuid import uuid4
from .contracts import clone


def now():
    return datetime.now(timezone.utc).isoformat()


class RunStore:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def directory(self, run_id):
        if not isinstance(run_id, str) or not re.fullmatch(r'[0-9a-f]{32}', run_id):
            raise ValueError('Invalid run ID')
        directory = self.root / run_id
        if directory.is_symlink():
            raise ValueError('Symlinked run directories are not allowed')
        return directory

    def create(self, spec):
        run_id = uuid4().hex
        self.directory(run_id).mkdir()
        state = {'schema_version': 1, 'run_id': run_id, 'created_at': now(),
                 'status': 'draft', 'spec': clone(spec), 'plan': None,
                 'approval': None, 'review': None, 'report': None, 'events': []}
        self.save(state)
        return state

    def load(self, run_id):
        state = json.loads((self.directory(run_id) / 'run.json').read_text())
        if state.get('run_id') != run_id:
            raise ValueError('Run identity mismatch')
        return state

    def save(self, state):
        directory = self.directory(state['run_id'])
        data = json.dumps(state, indent=2, allow_nan=False) + '\n'
        fd, filename = tempfile.mkstemp(dir=directory, prefix='.run-', suffix='.tmp')
        try:
            with os.fdopen(fd, 'w') as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(filename, directory / 'run.json')
        finally:
            if os.path.exists(filename):
                os.unlink(filename)

    @contextmanager
    def locked(self, run_id):
        path = self.directory(run_id) / '.lock'
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            raise ValueError('Run is locked; do not replay an active/interrupted run') from None
        try:
            os.close(fd)
            yield self.load(run_id)
        finally:
            path.unlink()

    def event(self, state, event, data):
        state['events'].append({'at': now(), 'event': event, 'data': clone(data)})
        self.save(state)
