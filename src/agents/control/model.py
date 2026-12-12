"""Optional OpenAI-compatible Chat Completions JSON adapter (stdlib only).
No API calls on construction. Endpoint/model/key come from explicit environment
configuration; no provider assumed and no credentials recorded in run artifacts.
"""
import json
import os
from typing import Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler


class JSONModel(Protocol):
    def complete(self, system: str, payload: dict) -> dict: ...


class ModelError(RuntimeError):
    pass


def parse_object(text):
    def pairs(items):
        obj = {}
        for key, value in items:
            if key in obj:
                raise ValueError('Duplicate JSON key')
            obj[key] = value
        return obj
    def constant(value):
        raise ValueError('Nonfinite JSON constant')
    result = json.loads(text, object_pairs_hook=pairs, parse_constant=constant)
    if not isinstance(result, dict):
        raise ValueError('Expected one JSON object, without Markdown fences')
    return result


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ModelError('Model endpoint redirects are disabled')


class OpenAICompatibleModel:
    def __init__(self, endpoint, model, api_key='', timeout_s=60):
        url = urlsplit(endpoint)
        local = url.hostname in {'localhost', '127.0.0.1', '::1'}
        if (not url.hostname or url.username or url.password or url.query or url.fragment or
                not (url.scheme == 'https' or (local and url.scheme == 'http'))):
            raise ValueError('Use an HTTPS endpoint (HTTP allowed only on localhost), without credentials/query')
        if not isinstance(model, str) or not model.strip():
            raise ValueError('A model ID is required')
        if not 0 < timeout_s <= 300:
            raise ValueError('timeout_s must be in (0, 300]')
        self.endpoint, self.model = endpoint, model
        self._api_key, self.timeout_s = api_key, timeout_s

    @classmethod
    def from_env(cls):
        endpoint = os.environ.get('LV_AGENT_API_URL', '')
        model = os.environ.get('LV_AGENT_MODEL', '')
        if not endpoint or not model:
            raise ModelError('Set LV_AGENT_API_URL (full chat/completions endpoint) and LV_AGENT_MODEL')
        return cls(endpoint, model, os.environ.get('LV_AGENT_API_KEY', ''))

    def complete(self, system, payload):
        body = {'model': self.model, 'messages': [
            {'role': 'system', 'content': system},
            {'role': 'user', 'content': json.dumps(payload, allow_nan=False)}],
            'response_format': {'type': 'json_object'}}
        headers = {'Content-Type': 'application/json'}
        if self._api_key:
            headers['Authorization'] = 'Bearer ' + self._api_key
        request = Request(self.endpoint, data=json.dumps(body).encode(), headers=headers, method='POST')
        try:
            with build_opener(NoRedirect()).open(request, timeout=self.timeout_s) as response:
                raw = response.read(2_000_001)
            if len(raw) > 2_000_000:
                raise ModelError('Model response exceeded 2 MB')
            envelope = json.loads(raw)
            choice = envelope['choices'][0]
            if choice.get('finish_reason') != 'stop':
                raise ModelError('Incomplete or unsupported model response')
            return parse_object(choice['message']['content'])
        except HTTPError as exc:
            raise ModelError(f'Model HTTP error {exc.code}; response body omitted') from None
        except (URLError, TimeoutError, OSError):
            raise ModelError('Model request failed or timed out') from None
        except (KeyError, IndexError, ValueError, TypeError) as exc:
            raise ModelError('Invalid model JSON response') from exc
