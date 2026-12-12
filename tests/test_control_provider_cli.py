"""Offline transport/CLI checks; no credentials or external model calls."""
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from src.agents.control.model import OpenAICompatibleModel, ModelError, NoRedirect, parse_object

ROOT = Path(__file__).resolve().parents[1]


class ProviderTests(unittest.TestCase):
    def test_parser_rejects_fences_duplicates_nonfinite_and_arrays(self):
        for raw in ['```json\n{}\n```', '{"a":1,"a":2}', '{"a":NaN}', '[]']:
            with self.assertRaises(ValueError):
                parse_object(raw)

    def test_remote_plain_http_and_embedded_credentials_rejected(self):
        for url in ['http://example.com/chat', 'https://user:pass@example.com/chat',
                    'https://example.com/chat?api_key=secret']:
            with self.assertRaises(ValueError):
                OpenAICompatibleModel(url, 'test')

    def test_adapter_payload_and_parse(self):
        raw = json.dumps({'choices': [{'finish_reason': 'stop', 'message': {
            'content': '{"summary":"test", "risks":[]}'}}]}).encode()
        with patch('src.agents.control.model.build_opener') as opener:
            opener.return_value.open.return_value = io.BytesIO(raw)
            model = OpenAICompatibleModel('https://example.test/v1/chat/completions', 'test-model')
            result = model.complete('test-system', {'spec': 'synthetic'})
            self.assertEqual(result['summary'], 'test')
            request = opener.return_value.open.call_args.args[0]
            body = json.loads(request.data)
            self.assertEqual(body['model'], 'test-model')
            self.assertEqual(body['messages'][0]['content'], 'test-system')
            self.assertEqual(opener.return_value.open.call_args.kwargs['timeout'], 60)

    def test_truncated_response_rejected(self):
        raw = b'{"choices":[{"finish_reason":"length","message":{"content":"{}"}}]}'
        with patch('src.agents.control.model.build_opener') as opener:
            opener.return_value.open.return_value = io.BytesIO(raw)
            with self.assertRaises(ModelError):
                OpenAICompatibleModel('https://example.test/chat', 'test').complete('s', {})

    def test_redirects_disabled(self):
        with self.assertRaises(ModelError):
            NoRedirect().redirect_request(None, None, 302, '', {}, 'https://elsewhere.test')


class CLITests(unittest.TestCase):
    def test_create_approve_and_blocked_run_without_network(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = [sys.executable, str(ROOT / 'scripts/control_agents.py'), '--runs-dir', tmp]
            def call(*args):
                return subprocess.run(base + list(args), capture_output=True, text=True)
            draft = call('create', str(ROOT / 'examples/control_agents/draft_spec.json'))
            self.assertEqual(draft.returncode, 0, draft.stderr)
            state = json.loads(draft.stdout)
            rid, digest = state['run_id'], state['current_spec_hash']
            denied = call('run', rid)
            self.assertEqual(denied.returncode, 1)
            approved = call('approve', rid, '--spec-hash', digest, '--by', 'cli-test-human',
                            '--note', 'Synthetic workflow test, no physics claim')
            self.assertEqual(approved.returncode, 0, approved.stderr)
            blocked = call('run', rid)
            self.assertEqual(blocked.returncode, 2, blocked.stderr)
            state = json.loads(blocked.stdout)
            self.assertEqual(state['status'], 'blocked')
            self.assertIn('version does not match', state['report']['reason'])
            self.assertFalse(any(e['event'] == 'model_request' for e in state['events']))


if __name__ == '__main__':
    unittest.main()
