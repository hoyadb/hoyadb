from email.message import Message
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import receiver as r
v = r.v
from test_reports import fixture, encode


def headers(**changes):
    result = Message()
    for key, value in {'Content-Length': '2', 'Content-Type': 'application/json', **changes}.items():
        if value is not None: result[key] = value
    return result


class ReceiverTests(unittest.TestCase):
    def test_exact_framing_reads_only_declared_bytes(self):
        body = io.BytesIO(b'{}unread')
        self.assertEqual(r.read_body(headers(), body, 10, lambda: 0), b'{}')
        self.assertEqual(body.read(), b'unread')

    def test_missing_duplicate_chunked_bad_length_and_content_type_reject(self):
        cases = [headers(**{'Content-Length': None}), headers(**{'Content-Length': '-1'}),
                 headers(**{'Content-Length': str(v.MAX_BODY + 1)}),
                 headers(**{'Content-Length': '2,2'}), headers(**{'Content-Type': 'text/plain'}),
                 headers(**{'Transfer-Encoding': 'chunked'}), headers(**{'Expect': '100-continue'})]
        duplicate = headers(); duplicate['Content-Length'] = '2'; cases.append(duplicate)
        for value in cases:
            with self.subTest(headers=list(value)):
                with self.assertRaises(v.Invalid): r.read_body(value, io.BytesIO(b'{}'), 10, lambda: 0)

    def test_truncation_deadline_and_slow_partial_reads_reject(self):
        with self.assertRaises(v.Invalid): r.read_body(headers(), io.BytesIO(b'{'), 10, lambda: 0)
        with self.assertRaises(v.Invalid): r.read_body(headers(), io.BytesIO(b'{}'), 10, lambda: 10)
        class Slow(io.BytesIO):
            def read(self, count): return super().read(1)
        clock = iter([0, 0, 11])
        with self.assertRaises(v.Invalid): r.read_body(headers(), Slow(b'{}'), 10, lambda: next(clock, 11))

    def test_capture_preserves_raw_bytes_and_requires_all_writer_then_reader(self):
        with tempfile.TemporaryDirectory() as name:
            capture = r.Capture(Path(name))
            values = [encode(value) for value in fixture()]
            for index, raw in enumerate(values, 1):
                capture.accept(raw)
                self.assertEqual((Path(name) / f'request-{index:03d}.raw.json').read_bytes(), raw)
            self.assertTrue(capture.result()['complete'])

    def test_missing_duplicate_extra_invalid_report_latches_failure(self):
        good = [encode(value) for value in fixture()]
        for values in [good[:-1], [good[0], good[0]], [*good, good[-1]], [b'{}']]:
            with tempfile.TemporaryDirectory() as name:
                capture = r.Capture(Path(name))
                try:
                    for raw in values: capture.accept(raw)
                except v.Invalid: pass
                with self.assertRaises(v.Invalid): capture.result()
                if len(values) >= 3:
                    self.assertIsNotNone(capture.failure)

    def test_validated_ready_marker_never_precedes_raw_validation(self):
        import hashlib,json
        with tempfile.TemporaryDirectory() as name:
            out=Path(name);capture=r.Capture(out);raw=encode(fixture()[0])
            capture.accept(raw)
            self.assertEqual(json.loads((out/'request-001.ready').read_bytes()),{'sha256':hashlib.sha256(raw).hexdigest()})
        with tempfile.TemporaryDirectory() as name:
            out=Path(name);capture=r.Capture(out)
            with self.assertRaises(v.Invalid):capture.accept(b'{}')
            self.assertTrue((out/'request-001.raw.json').is_file())
            self.assertFalse((out/'request-001.ready').exists())

    def test_transport_failure_cannot_be_erased_by_three_valid_reports(self):
        with tempfile.TemporaryDirectory() as name:
            capture = r.Capture(Path(name)); capture.fail('request-timeout')
            try:
                for value in fixture(): capture.accept(encode(value))
            except v.Invalid: pass
            with self.assertRaises(v.Invalid): capture.result()
            self.assertEqual(capture.failure, 'request-timeout')

    def test_owned_bind_preserves_numeric_name_port_without_hostname_lookup(self):
        server = object.__new__(r.LoopbackServer)
        server.server_address = ('127.0.0.1', 8781)
        with patch.object(r.socketserver.TCPServer, 'server_bind') as bind, \
             patch('socket.getfqdn', side_effect=AssertionError('unexpected DNS')):
            server.server_bind()
        bind.assert_called_once_with(server)
        self.assertEqual((server.server_name, server.server_port), ('127.0.0.1', 8781))

    def test_incomplete_connection_is_failure_and_absolute_guard_is_finite(self):
        handler = object.__new__(r.Handler)
        handler.server = Mock(deadline=600, capture=Mock())
        handler.connection = Mock()
        guard = Mock()
        with patch.object(r.threading, 'Timer', return_value=guard) as timer, \
             patch.object(r.time, 'monotonic', return_value=0), \
             patch.object(r.BaseHTTPRequestHandler, 'handle'):
            handler.handle()
        timer.assert_called_once_with(10, handler.expire)
        guard.start.assert_called_once(); guard.cancel.assert_called_once(); guard.join.assert_called_once_with(timeout=1)
        handler.server.capture.fail.assert_called_once_with('request-incomplete')
        handler.expire()
        handler.connection.shutdown.assert_called_once_with(r.socket.SHUT_RDWR)

    def test_mocked_receiver_observes_quiet_window_and_rejects_an_extra_request(self):
        for extra in [False, True]:
            with tempfile.TemporaryDirectory() as name:
                root = Path(name).resolve(); out = root / 'capture-test'
                server = Mock(); pending = [encode(value) for value in fixture()]
                if extra: pending.append(pending[-1])
                clock = [0]
                def now(): clock[0] += 0.1; return clock[0]
                def request():
                    if pending:
                        try: server.capture.accept(pending.pop(0))
                        except v.Invalid: pass
                server.handle_request.side_effect = request
                with patch.object(r, 'verify_inputs', return_value=6), \
                     patch.object(r, 'LoopbackServer', return_value=server) as factory, \
                     patch.object(r.time, 'monotonic', side_effect=now), patch('builtins.print'):
                    result = r.run(out, root, root)
                factory.assert_called_once_with(('127.0.0.1', 8781), r.Handler)
                server.server_close.assert_called_once()
                self.assertEqual(result['complete'], not extra)
                self.assertEqual(result['received_requests'], 4 if extra else 3)

    def test_occupied_port_failure_never_claims_complete_or_uses_an_alternate(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name).resolve()
            with patch.object(r, 'verify_inputs', return_value=6), \
                 patch.object(r, 'LoopbackServer', side_effect=OSError('LOCAL PRIVATE SENTINEL')) as factory:
                result = r.run(root / 'capture-test', root, root)
            self.assertFalse(result['complete'])
            self.assertEqual(factory.call_count, 1)
            self.assertNotIn('SENTINEL', str(result))

    def test_server_close_failure_retains_outcome_and_never_claims_complete(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name).resolve(); out = root / 'capture-close'; server = Mock()
            pending = [encode(value) for value in fixture()]; clock = [0]
            def now(): clock[0] += 0.1; return clock[0]
            def request():
                if pending: server.capture.accept(pending.pop(0))
            server.handle_request.side_effect = request
            server.server_close.side_effect = OSError('PRIVATE SENTINEL')
            with patch.object(r, 'verify_inputs', return_value=6), \
                 patch.object(r, 'LoopbackServer', return_value=server), \
                 patch.object(r.time, 'monotonic', side_effect=now), patch('builtins.print'):
                result = r.run(out, root, root)
            self.assertFalse(result['complete'])
            self.assertFalse(result['server_closed'])
            self.assertTrue((out / 'outcome.json').is_file())
            self.assertNotIn('SENTINEL', str(result))

    def test_unexpected_handler_failure_latches_incomplete_without_terminal_trace(self):
        server = object.__new__(r.LoopbackServer)
        server.capture = Mock()
        with patch('sys.stderr', io.StringIO()) as stderr:
            server.handle_error(Mock(), ('127.0.0.1', 12345))
        server.capture.fail.assert_called_once_with('request-handler')
        self.assertEqual(stderr.getvalue(), '')


if __name__ == '__main__': unittest.main(verbosity=2)
