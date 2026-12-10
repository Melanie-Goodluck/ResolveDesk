"""Groq adapter for the existing validated native routing path; no provider tools."""
import json
import os
from types import SimpleNamespace as NS
import httpx

MODEL = 'openai/gpt-oss-20b'


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate model argument')
        result[key] = value
    return result


class HostedClient:
    def chat(self, *, messages, tools=None, format=None, **kwargs):
        key = os.environ.get('GROQ_API_KEY')
        if not key:
            raise ConnectionError('Hosted AI is not configured.')
        payload = dict(model=MODEL, messages=messages, temperature=0,
                       max_completion_tokens=1200, reasoning_effort='low', include_reasoning=False, stream=False)
        if tools:
            payload.update(tools=tools, tool_choice='required', parallel_tool_calls=False)
        if format:
            # JSON mode plus existing application schema validation; no reliance on
            # provider-side strict schema availability.
            payload['response_format'] = {'type': 'json_object'}
        with httpx.Client(timeout=45, trust_env=False) as client:
            response = client.post('https://api.groq.com/openai/v1/chat/completions',
                                   headers={'Authorization': 'Bearer '+key}, json=payload)
            response.raise_for_status()
            try:
                data = response.json()['choices'][0]
                message = data['message']
                calls = []
                for call in message.get('tool_calls') or []:
                    fn = call['function']
                    args = json.loads(fn['arguments'], object_pairs_hook=unique_object)
                    calls.append(NS(function=NS(name=fn['name'], arguments=args)))
                return NS(done_reason='stop' if data['finish_reason'] in ('stop', 'tool_calls') else data['finish_reason'],
                          message=NS(tool_calls=calls, content=message.get('content') or ''))
            except (ValueError, TypeError, KeyError, IndexError, AttributeError):
                # Invalid output is handled by the existing bounded routing recovery.
                return NS(done_reason='invalid', message=NS(tool_calls=[], content=''))
