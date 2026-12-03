"""Owned loopback report receiver. Importing/tests never start a listener."""
import argparse
import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
import importlib.util
import json
from pathlib import Path
import re
import socket
import socketserver
import threading
import time

PACKET = Path(__file__).resolve().parent
VALIDATOR_SHA256 = 'cb48cc265ff52a689c3b2a383c8032fea485b54e7fe4b43957687fe4ccae6636'
INPUT_SHA256 = 'b91d896ac50b52c40ae04d496606e1cb685788fc755331d2ea58419e9256b335'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def canonical(path):
    if path.is_symlink() or path.resolve(strict=True) != path or not path.is_file():
        raise ValueError('input-canonical')
    return path


source = canonical(PACKET / 'report_validator.py')
code = source.read_bytes()
if hashlib.sha256(code).hexdigest() != VALIDATOR_SHA256:
    raise ValueError('validator-pin')
v = importlib.util.module_from_spec(importlib.util.spec_from_file_location('fixed_runtime_report_validator', source))
exec(compile(code, str(source), 'exec'), v.__dict__)

HOST, PORT, PATH = '127.0.0.1', 8781, '/report'
REQUEST_SECONDS, TOTAL_SECONDS, QUIET_SECONDS = 10, 600, 2


def read_body(headers, stream, deadline, clock):
    lengths = headers.get_all('Content-Length', [])
    types = headers.get_all('Content-Type', [])
    if (len(lengths) != 1 or not re.fullmatch('[1-9][0-9]{0,8}', lengths[0])
            or int(lengths[0]) > v.MAX_BODY or len(types) != 1 or types[0].lower() != 'application/json'
            or headers.get_all('Transfer-Encoding') or headers.get_all('Expect')):
        raise v.Invalid('request-framing')
    length, chunks = int(lengths[0]), []
    while length:
        if clock() >= deadline:
            raise v.Invalid('request-timeout')
        chunk = stream.read(min(length, 65536))
        if clock() >= deadline:
            raise v.Invalid('request-timeout')
        if not chunk:
            raise v.Invalid('request-truncated')
        chunks.append(chunk); length -= len(chunk)
    return b''.join(chunks)


class Capture:
    def __init__(self, out):
        self.out, self.raw, self.failure = Path(out), [], None

    def fail(self, code):
        if self.failure is None: self.failure = code

    def accept(self, raw):
        if self.failure is not None:
            raise v.Invalid(self.failure)
        if type(raw) is not bytes or len(raw) > v.MAX_BODY:
            self.fail('request-size'); raise v.Invalid(self.failure)
        self.raw.append(raw)
        index = len(self.raw)
        with (self.out / f'request-{index:03d}.raw.json').open('xb') as stream:
            stream.write(raw)
        try:
            if index > len(v.MODES):
                raise v.Invalid('report-extra')
            v.validate_report(raw, v.MODES[index - 1])
            if index == len(v.MODES):
                v.validate_reports(self.raw)
        except v.Invalid as error:
            self.fail(str(error)); raise
        # A caller waiting for the owned launch must not mistake a partially
        # written or invalid raw report for a completed success. Raw evidence
        # above remains available even when validation fails.
        with (self.out / f'request-{index:03d}.ready').open('x') as stream:
            json.dump({'sha256': hashlib.sha256(raw).hexdigest()}, stream)

    def result(self):
        if self.failure is not None:
            raise v.Invalid(self.failure)
        return v.validate_reports(self.raw)


class LoopbackServer(HTTPServer):
    allow_reuse_address = False

    def server_bind(self):
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address

    def handle_error(self, _request, _client_address):
        self.capture.fail('request-handler')


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.0'

    def log_message(self, *_args):
        pass  # Raw bodies/errors remain in the owned output, never terminal logs.

    def expire(self):
        self.server.capture.fail('request-timeout')
        try:
            self.connection.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass

    def handle(self):
        self.replied = False
        budget = min(REQUEST_SECONDS, max(0, self.server.deadline - time.monotonic()))
        if not budget:
            self.server.capture.fail('receiver-timeout'); return
        self.request_deadline = time.monotonic() + budget
        self.connection.settimeout(budget)
        # An absolute timer bounds slow request lines/headers as well as body
        # reads. It affects this accepted socket only, including slow trickles.
        guard = threading.Timer(budget, self.expire)
        guard.daemon = True
        guard.start()
        try:
            super().handle()
        finally:
            guard.cancel()
            guard.join(timeout=1)
            if not self.replied:
                self.server.capture.fail('request-incomplete')

    def reply(self, status):
        body = b'{}'
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Connection', 'close')
        self.end_headers(); self.wfile.write(body)
        self.replied = True

    def send_error(self, *_args, **_kwargs):
        self.server.capture.fail('request-protocol')
        self.reply(400)

    def do_POST(self):
        try:
            if self.path != PATH or self.client_address[0] != HOST:
                raise v.Invalid('request-route')
            raw = read_body(self.headers, self.rfile, self.request_deadline, time.monotonic)
            self.server.capture.accept(raw)
            self.reply(200)
        except v.Invalid as error:
            self.server.capture.fail(str(error)); self.reply(400)
        except (OSError, TimeoutError):
            self.server.capture.fail('request-io')


def verify_inputs(source_root):
    path = canonical(PACKET / 'consumer-inputs.json')
    if sha(path) != INPUT_SHA256 or sha(canonical(PACKET / 'report_validator.py')) != VALIDATOR_SHA256:
        raise ValueError('input-pin')
    data = json.loads(path.read_bytes())
    for name, digest in data['files'].items():
        if sha(canonical(source_root / name)) != digest:
            raise ValueError('consumer-source-drift')
    return len(data['files'])


def run(out, source_root, output_root):
    if (not out.is_absolute() or out.parent != output_root or output_root.resolve(strict=True) != output_root or output_root.is_symlink()
            or not re.fullmatch('capture-[A-Za-z0-9_-]+', out.name)):
        raise ValueError('fresh-owned-output')
    out.mkdir(mode=0o700)
    capture, server = Capture(out), None
    result = {'complete': False, 'status': 'INCOMPLETE'}
    driver = sha(canonical(Path(__file__)))
    try:
        verify_inputs(source_root)
        deadline = time.monotonic() + TOTAL_SECONDS
        server = LoopbackServer((HOST, PORT), Handler)
        server.capture, server.deadline, server.timeout = capture, deadline, 0.25
        print(json.dumps({'listening': True, 'host': HOST, 'port': PORT}), flush=True)
        quiet = None
        while capture.failure is None:
            now = time.monotonic()
            if now >= deadline:
                capture.fail('receiver-timeout'); break
            if len(capture.raw) == len(v.MODES):
                if quiet is None: quiet = min(deadline, now + QUIET_SECONDS)
                if now >= quiet: break
            server.handle_request()
        result.update(capture.result(), status='REPORTS-VALIDATED')
    except Exception as error:
        result['problem'] = str(error) if isinstance(error, v.Invalid) else 'receiver-error'
        (out / 'failure-local.txt').write_text(repr(error))
    finally:
        result['server_closed'] = server is None
        if server is not None:
            try:
                server.server_close()
                result['server_closed'] = True
            except BaseException as error:
                result.update(complete=False, status='INCOMPLETE', problem='server-close')
                (out / 'close-failure-local.txt').write_text(repr(error))
        try:
            verify_inputs(source_root)
            if sha(canonical(Path(__file__))) != driver: raise ValueError('receiver-drift')
            result['source_pins_unchanged'] = True
        except Exception:
            result.update(complete=False, status='INCOMPLETE', source_pins_unchanged=False)
        result['received_requests'] = len(capture.raw)
        (out / 'outcome.json').write_text(json.dumps(result, indent=2, sort_keys=True) + '\n')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--source-root', required=True, type=Path)
    parser.add_argument('--output-root', required=True, type=Path)
    args = parser.parse_args()
    outcome = run(args.out, args.source_root, args.output_root)
    print(json.dumps(outcome, sort_keys=True))
    raise SystemExit(0 if outcome['complete'] else 1)
