import unittest
from unittest.mock import patch, MagicMock
from hosted_model import HostedClient, MODEL
from support_service import investigate_support, SupportUnavailable


class HostedModelTests(unittest.TestCase):
    def response(self, arguments='{"order_id":"RD-1001"}', finish='tool_calls'):
        return {'choices': [{'finish_reason': finish, 'message': {'tool_calls': [
            {'function': {'name': 'lookup_order', 'arguments': arguments}}]}}]}

    def client(self, data):
        response = MagicMock()
        response.json.return_value = data
        client = MagicMock()
        client.__enter__.return_value.post.return_value = response
        return client

    def test_native_shape_and_server_only_request(self):
        client = self.client(self.response())
        with patch.dict('os.environ', {'GROQ_API_KEY': 'test-secret'}), patch('hosted_model.httpx.Client', return_value=client):
            result = HostedClient().chat(messages=[{'role': 'user', 'content': 'RD-1001'}], tools=[{'type': 'function'}])
        self.assertEqual(result.message.tool_calls[0].function.arguments, {'order_id': 'RD-1001'})
        self.assertEqual(result.done_reason, 'stop')
        payload = client.__enter__.return_value.post.call_args.kwargs['json']
        self.assertEqual(payload['model'], MODEL)
        self.assertFalse(payload['parallel_tool_calls'])
        self.assertNotIn('api_key', payload)

    def test_malformed_and_truncated_output_not_valid_routes(self):
        from support_service import native_route
        for arguments, finish in [('bad-json', 'tool_calls'), ('{"order_id":"RD-1001"}', 'length')]:
            with patch.dict('os.environ', {'GROQ_API_KEY': 'test-secret'}), patch('hosted_model.httpx.Client', return_value=self.client(self.response(arguments, finish))):
                result = HostedClient().chat(messages=[])
            self.assertIsNone(native_route(result, {'RD-1001'}))

    def test_missing_key_does_not_contact_provider(self):
        with patch.dict('os.environ', {'GROQ_API_KEY': ''}), patch('hosted_model.httpx.Client') as http:
            with self.assertRaises(ConnectionError):
                HostedClient().chat(messages=[])
            http.assert_not_called()
