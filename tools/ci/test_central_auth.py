"""Read-only Central authentication probes must distinguish protected from public errors."""
import base64
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch
from urllib.error import HTTPError


class CentralAuth(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).with_name('central_auth.py')
        spec = importlib.util.spec_from_file_location('central_auth', path)
        self.module = importlib.util.module_from_spec(spec); spec.loader.exec_module(self.module)
        self.token = base64.b64encode(b'synthetic-user:synthetic-password').decode()

    def probe(self, codes):
        calls = []
        def fake(request, **kwargs):
            calls.append(request)
            self.assertEqual(request.method, 'POST')
            self.assertIn('/api/v1/publisher/status?id=', request.full_url)
            self.assertNotIn('/upload', request.full_url)
            self.assertEqual(request.data, b'')
            raise HTTPError(request.full_url, codes[len(calls)-1], 'synthetic', {}, None)
        with patch.object(self.module, 'urlopen', side_effect=fake): result = self.module.check(self.token)
        self.assertIsNone(calls[0].get_header('Authorization'))
        self.assertEqual(calls[1].get_header('Authorization'), 'Bearer ' + self.token)
        return result

    def test_authenticated_not_found_differs_from_anonymous_denial(self):
        self.assertEqual(self.probe([401, 404]), {'authentication': 'accepted-by-protected-lookup', 'namespace_permissions': 'unverified'})

    def test_denied_token_is_not_validated(self):
        with self.assertRaisesRegex(ValueError, 'authentication probe failed'): self.probe([401, 401])

    def test_public_not_found_cannot_validate_a_token(self):
        with self.assertRaisesRegex(ValueError, 'authentication probe failed'): self.probe([404, 404])

    def test_token_format_is_checked_without_network(self):
        with patch.object(self.module, 'urlopen') as request:
            for token in ['', 'not-base64', base64.b64encode(b'no-separator').decode(), self.token + '\nembedded']:
                with self.assertRaisesRegex(ValueError, 'token format'): self.module.check(token)
            request.assert_not_called()


if __name__ == '__main__': unittest.main()
