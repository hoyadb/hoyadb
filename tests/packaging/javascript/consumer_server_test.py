"""Application fixture tests preserve integer/float kinds and tuple correlations."""
import unittest
import json
import os
from pathlib import Path
import re
import selectors
import subprocess
import sys
import tempfile
import textwrap
import time
import urllib.request
from consumer_server import outcomes


class Outcomes(unittest.TestCase):
    def test_command_business_echo_keeps_arbitrary_precision(self):
        args = {'min': -9223372036854775808, 'max': 9223372036854775807, 'float': 42.0}
        self.assertEqual(outcomes([{'idempotencyKey': 'k', 'command': 'arbitrary-v1', 'args': args}]), [{'idempotencyKey': 'k', 'status': 'applied', 'result': args}])
        self.assertIsInstance(outcomes([{'idempotencyKey': 'k', 'command': 'arbitrary-v1', 'args': args}])[0]['result']['float'], float)

    def test_mixed_reversed_results_keep_each_entity_write_id(self):
        values = [{'idempotencyKey': 'k', 'command': 'one-v1', 'args': {}}, *[{'table': 'caller_table', 'recordId': 'same', 'writeId': key, 'op': 'create' if key == 'a' else 'update', 'changes': {}} for key in ['a', 'b']]]
        result = outcomes(values)
        self.assertEqual([value.get('writeId', value.get('idempotencyKey')) for value in result], ['b', 'a', 'k'])
        self.assertEqual(result[1]['result'], {'id': 'same', 'created': True, 'echo': {}})

    def test_business_rejection_is_an_explicit_outcome(self):
        self.assertEqual(outcomes([{'idempotencyKey': 'k', 'command': 'one-v1', 'args': {}}], 'rejected'), [{'idempotencyKey': 'k', 'status': 'rejected', 'reason': 'application fixture rejection'}])


class NumericLoopbackStartup(unittest.TestCase):
    def test_numeric_loopback_serves_static_and_business_requests_without_dns(self):
        with tempfile.TemporaryDirectory(prefix='hoyadb-server-no-dns-') as tmp:
            (Path(tmp) / 'probe.html').write_text('owned numeric loopback fixture')
            server = Path(__file__).with_name('consumer_server.py')
            launcher = textwrap.dedent('''
                import runpy, socket, sys
                from http.server import ThreadingHTTPServer
                from unittest.mock import patch
                original_serve = ThreadingHTTPServer.serve_forever
                def serve(server, *args, **kwargs):
                    print('FIXTURE_BOUND', server.server_name, server.server_port, flush=True)
                    original_serve(server, *args, **kwargs)
                def lookup(*args, **kwargs):
                    raise AssertionError('numeric loopback fixture requested DNS')
                sys.argv = [sys.argv[1], '--port', '0']
                with (patch.object(socket, 'getfqdn', side_effect=lookup),
                      patch.object(socket, 'gethostbyaddr', side_effect=lookup),
                      patch.object(ThreadingHTTPServer, 'serve_forever', serve)):
                    runpy.run_path(sys.argv[0], run_name='__main__')
            ''')
            process = subprocess.Popen([sys.executable, '-c', launcher, str(server)], cwd=tmp,
                                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            output, errors = bytearray(), bytearray()
            try:
                with selectors.DefaultSelector() as selector:
                    selector.register(process.stdout, selectors.EVENT_READ, output)
                    selector.register(process.stderr, selectors.EVENT_READ, errors)
                    deadline = time.monotonic() + 5
                    bound = None
                    while time.monotonic() < deadline:
                        for key, _ in selector.select(timeout=0.1):
                            chunk = os.read(key.fileobj.fileno(), 65536)
                            if chunk: key.data.extend(chunk)
                            else: selector.unregister(key.fileobj)
                        self.assertIsNone(process.poll(), errors.decode(errors='replace'))
                        bound = re.search(rb'FIXTURE_BOUND (\S+) (\d+)', output)
                        if bound: break
                    self.assertIsNotNone(bound, 'numeric loopback fixture never bound')
                    self.assertEqual(bound[1], b'127.0.0.1')
                    port = int(bound[2])
                    self.assertGreater(port, 0)
                    client = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                    base = f'http://127.0.0.1:{port}'
                    with client.open(base + '/probe.html', timeout=2) as reply:
                        self.assertEqual(reply.read().decode(), 'owned numeric loopback fixture')
                    values = [{'idempotencyKey': 'k', 'command': 'echo-v1', 'args': {'value': 42.0}},
                              {'table': 'caller_table', 'recordId': 'row', 'writeId': 'w', 'op': 'create', 'changes': {'value': 1}}]
                    request = urllib.request.Request(base + '/hoyadb/commands', json.dumps(values).encode(),
                                                     {'Content-Type': 'application/json'})
                    with client.open(request, timeout=2) as reply:
                        self.assertEqual(json.load(reply), [
                            {'table': 'caller_table', 'recordId': 'row', 'writeId': 'w', 'status': 'applied',
                             'result': {'id': 'row', 'created': True, 'echo': {'value': 1}}},
                            {'idempotencyKey': 'k', 'status': 'applied', 'result': {'value': 42.0}}])
                    request.add_header('X-Hoya-Mode', 'rejected')
                    with client.open(request, timeout=2) as reply:
                        self.assertEqual([entry['status'] for entry in json.load(reply)], ['rejected', 'rejected'])
            finally:
                process.terminate()
                try: process.communicate(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill(); process.communicate()


class StartupDiagnostics(unittest.TestCase):
    def test_one_shot_watchdog_preserves_serving_and_excludes_response_data(self):
        with tempfile.TemporaryDirectory(prefix='hoyadb-server-observation-') as tmp:
            private = 'owned-fixture-private-response-content'
            (Path(tmp) / 'probe.html').write_text(private)
            server = Path(__file__).with_name('consumer_server.py')
            process = subprocess.Popen([sys.executable, str(server), '--port', '0', '--diagnose-startup'],
                                       cwd=tmp, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            output, errors = bytearray(), bytearray()
            try:
                with selectors.DefaultSelector() as selector:
                    selector.register(process.stdout, selectors.EVENT_READ, output)
                    selector.register(process.stderr, selectors.EVENT_READ, errors)
                    deadline = time.monotonic() + 22
                    port = None
                    while time.monotonic() < deadline:
                        for key, _ in selector.select(timeout=0.1):
                            chunk = os.read(key.fileobj.fileno(), 65536)
                            if chunk: key.data.extend(chunk)
                            else: selector.unregister(key.fileobj)
                        self.assertIsNone(process.poll(), errors.decode(errors='replace'))
                        if port is None:
                            match = re.search(rb'HOYADB_FIXTURE_SERVER listening port=(\d+)', output)
                            if match:
                                port = int(match[1])
                                client = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                                with client.open(f'http://127.0.0.1:{port}/probe.html', timeout=2) as reply:
                                    self.assertEqual(reply.read().decode(), private)
                        if b'Timeout (0:00:15)!' in errors and b'serve_forever' in errors:
                            break
                    self.assertIsNotNone(port, 'diagnostic fixture never listened')
                    self.assertIn(b'Timeout (0:00:15)!', errors)
                    self.assertIn(b'serve_forever', errors)
                    self.assertEqual(errors.count(b'Timeout (0:00:15)!'), 1)
                    self.assertNotIn(private.encode(), output + errors)
                    with client.open(f'http://127.0.0.1:{port}/probe.html', timeout=2) as reply:
                        self.assertEqual(reply.read().decode(), private)
            finally:
                process.terminate()
                try: process.communicate(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill(); process.communicate()


if __name__ == '__main__':
    unittest.main()
