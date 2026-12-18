import importlib.util
import pathlib
import subprocess
import unittest
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('verify', ROOT / 'scripts/verify.py')
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)


class VerifyTests(unittest.TestCase):
    def config(self):
        return dict(domains=['proxy.test'], ipv4=['192.0.2.10'], ipv6=[],
                    users=[dict(username='fixture', password='fixture-only')],
                    site_marker='Welcome', application=True,
                    target='https://example.com/', target_marker='Example')

    @patch.object(verify, 'run')
    def test_dns_answer_and_empty_aaaa(self, run):
        run.return_value = subprocess.CompletedProcess([], 0, ';; status: NOERROR, id: 1\nproxy.test. 10 IN A 192.0.2.10\n', '')
        self.assertEqual(verify.dns_records('proxy.test', 'A'), {'192.0.2.10'})
        self.assertEqual(verify.dns_records('proxy.test', 'AAAA'), set())

    @patch.object(verify, 'dns_records', side_effect=[{'192.0.2.10'}, {'2001:db8::1'}])
    def test_stale_aaaa_rejected(self, _):
        with self.assertRaisesRegex(ValueError, 'AAAA'):
            verify.verify_dns(self.config())

    @patch.object(verify, 'curl_request')
    def test_authenticated_and_rejected(self, curl):
        curl.side_effect = [(0, '000', '200', 'Welcome'), (0, '200', '200', 'Example'),
                            (56, '400', '000', ''), (56, '403', '000', ''), (56, '403', '000', '')]
        verify.verify_http(self.config())

    @patch.object(verify, 'curl_request')
    def test_connection_failure_is_not_authorization_proof(self, curl):
        curl.side_effect = [(0, '000', '200', 'Welcome'), (0, '200', '200', 'Example'), (7, '000', '000', '')]
        with self.assertRaisesRegex(ValueError, 'CONNECT rejection'):
            verify.verify_http(self.config())

    @patch.object(verify, 'curl_request')
    def test_naive_redirect_and_early_connect(self, curl):
        curl.side_effect = [(0, '000', '200', 'Welcome'), (0, '200', '200', 'Example'),
                            (56, '308', '000', ''), (56, '308', '000', ''), (52, '200', '000', '')]
        verify.verify_http(self.config())
        self.assertEqual(curl.call_args.args[2], 'http://127.0.0.1:80/')

    @patch.object(verify, 'curl_request')
    def test_loopback_origin_response_fails(self, curl):
        curl.side_effect = [(0, '000', '200', 'Welcome'), (0, '200', '200', 'Example'),
                            (56, '308', '000', ''), (56, '407', '000', ''), (0, '200', '308', '')]
        with self.assertRaisesRegex(ValueError, 'loopback CONNECT'):
            verify.verify_http(self.config())

    @patch.object(verify, 'curl_request')
    def test_loopback_transport_failure_is_not_proof(self, curl):
        curl.side_effect = [(0, '000', '200', 'Welcome'), (0, '200', '200', 'Example'),
                            (56, '308', '000', ''), (56, '407', '000', ''), (7, '000', '000', '')]
        with self.assertRaisesRegex(ValueError, 'loopback CONNECT'):
            verify.verify_http(self.config())

    @patch.object(verify, 'run')
    def test_credentials_not_in_argv(self, run):
        run.return_value = subprocess.CompletedProcess([], 0, 'Example\n200 200', '')
        verify.curl_request('proxy.test', '192.0.2.10', 'https://example.com/', self.config()['users'][0], True)
        args, data = run.call_args.args
        self.assertIn('--proxytunnel', args)
        self.assertNotIn('fixture-only', ' '.join(args))
        self.assertIn('fixture-only', data)


if __name__ == '__main__':
    unittest.main()
