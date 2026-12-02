"""TC-0036 application-owned loopback transport fixture, not SDK networking."""
import argparse
import json
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from socketserver import TCPServer


def outcomes(values, mode='applied'):
    if not isinstance(values, list) or mode not in ('applied', 'rejected'):
        raise ValueError()
    result = []
    for envelope in values:
        if not isinstance(envelope, dict):
            raise ValueError()
        if 'writeId' in envelope:
            correlation = {key: envelope[key] for key in ('table', 'recordId', 'writeId')}
            business = {'id': envelope['recordId'], 'created': envelope['op'] == 'create', 'echo': envelope['changes']}
        else:
            correlation = {'idempotencyKey': envelope['idempotencyKey']}
            business = envelope['args']
        if not all(isinstance(value, str) for value in correlation.values()):
            raise ValueError()
        outcome = {'status': 'applied', 'result': business} if mode == 'applied' else {'status': 'rejected', 'reason': 'application fixture rejection'}
        result.append({**correlation, **outcome})
    return result[::-1]


class LoopbackHTTPServer(ThreadingHTTPServer):
    def server_bind(self):
        # This owned fixture uses a numeric loopback address, not a DNS identity.
        TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]


class Handler(SimpleHTTPRequestHandler):
    def do_POST(self):
        if self.path != '/hoyadb/commands':
            self.send_error(404)
            return
        try:
            size = int(self.headers.get('Content-Length', '-1'))
            if not 0 <= size <= 1048576:
                raise ValueError()
            values = json.loads(self.rfile.read(size).decode('utf-8'))
            result = outcomes(values, self.headers.get('X-Hoya-Mode', 'applied'))
            payload = json.dumps(result, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
        except (ValueError, KeyError, TypeError):
            self.send_error(400)
            return
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *_args):
        pass  # Fixture bodies/context/keys never enter automatic logs.


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=8878)
    parser.add_argument('--diagnose-startup', action='store_true')
    args = parser.parse_args()
    if args.diagnose_startup:
        import faulthandler
        faulthandler.dump_traceback_later(15, repeat=False, exit=False)
        print('HOYADB_FIXTURE_SERVER watchdog 15s', flush=True)
    server = LoopbackHTTPServer(('127.0.0.1', args.port), Handler)
    if args.diagnose_startup:
        print('HOYADB_FIXTURE_SERVER listening port=' + str(server.server_port), flush=True)
    server.serve_forever()
