"""Pure exact GeneralConsumer iOS report contract; no application/tool action."""
import hashlib
import json
import math

MAX_BODY = 256 * 1024
MODES = ('all', 'writer', 'reader')
CONFORMANCE = (
 'G01/G03/G04 unrelated A schema all typed cells and three relation kinds',
 'G01 unrelated B HasMany uses the same caller-defined facade',
 'G04 admitted In operands cross4096 and32766 through the existing core planner',
 'G11 keyed batch fitting full images and latest same-ID transitions stay exact',
 'G11 byte-exact terminal prefix progresses once without losing either event',
 'G03 core codecs preserve extrema Float Unicode and reject duplicates',
 'G05 membership columns count delegate shared observation groups',
 'G05 real managed count initial delivery and unpostponed deadline need no manual drain',
 'G06/G20/TC16 awaited handler immutable context optimistic rows and queue offline',
 'G19/G21/TC16 real fake transport correlates applied rejected and dropped ACK retries',
 'G12/G13/G14 passive async hooks preserve staged sequence authority and stale refetch',
 'G17/G18 mixed command entity correlation and checkpoint progress use shared core',
 'G02/G22 retained backend authored seven-step migration and failure preservation',
 'G05 managed prepare transition delivered without another operation',
 'G05 managed receive transition delivered without another operation',
 'G19 external wire receipt wakes sleeping local reconciliation before retry deadline',
)
SPECIAL = (
 'actual native original-frame/key/default-root/memory/capability guards',
 'RN public memory factory retains store, Busy/drop, failed and authored migration',
 'actual mixed native SDK/RN FIFO and suspended-false-reply release',
)
WALKTHROUGH = ('TC17.1', 'TC16.1', 'TC17.3', 'TC17.4', 'TC17.5', 'TC16.2',
               'TC16.7', 'TC16.8', 'TC16.3', 'TC16.4', 'TC16.5', 'TC16.6',
               'TC17.6', 'TC17.7', 'TC17.8')
EXTRAS = {
 'TC16.2': {'comparison': 'exact row/relation/subscription/command assertions repeated per real adapter'},
 'TC16.8': {'ordinary_id': 'test-fixed-id-001', 'command_id': 'local:test-fixed-id-001', 'approval': 'ADR-0035'},
 'TC17.8': {'network_successes': '0'},
}
WRITER = 'native writer durable queue/rows/profile'
READER = 'independent native reader wrong-key/lossless/retry/mapping'


class Invalid(ValueError):
    """Fixed report/transport code only; raw report data stays local."""


def expected_all():
    return ([{'name': name, 'ok': True} for name in SPECIAL]
        + [{'name': name, 'ok': True, 'engine': engine}
           for engine in ('native-memory', 'native-protected') for name in CONFORMANCE]
        + [{'id': name, 'ok': True, 'engine': 'native-protected', **EXTRAS.get(name, {})}
           for name in WALKTHROUGH]
        + [{'id': 'TC17.2', 'ok': True}])


def validate_report(raw, mode):
    if mode not in MODES or type(raw) is not bytes or not 0 < len(raw) <= MAX_BODY:
        raise Invalid('report-input')
    value = decode(raw)
    if (type(value) is not dict or set(value) != {'platform', 'mode', 'hermes', 'reports', 'failed'}
            or value['platform'] != 'ios' or value['mode'] != mode or value['hermes'] is not True
            or type(value['failed']) is not int or type(value['reports']) is not list):
        raise Invalid('report-header')
    rows = value['reports']
    if any(type(row) is not dict for row in rows):
        raise Invalid('report-row')
    actual_failed = sum(row.get('ok') is not True for row in rows)
    if value['failed'] != actual_failed or actual_failed:
        raise Invalid('report-failures')
    if mode == 'all':
        expected = {identity(row): row for row in expected_all()}
        if len(rows) != len(expected):
            raise Invalid('case-count')
        seen = set()
        for row in rows:
            key = identity(row)
            if key in seen:
                raise Invalid('case-duplicate')
            seen.add(key)
            if key not in expected or row != expected[key]:
                raise Invalid('case-identity')
        if seen != set(expected):
            raise Invalid('case-set')
    else:
        keys = {'name', 'ok', 'envelope'} | ({'key'} if mode == 'writer' else set())
        if (len(rows) != 1 or set(rows[0]) != keys
                or rows[0]['name'] != (WRITER if mode == 'writer' else READER)):
            raise Invalid('persistence-report')
        envelope = rows[0]['envelope']
        if type(envelope) is not str or not envelope:
            raise Invalid('envelope-shape')
        try:
            encoded = envelope.encode('utf-8')
        except UnicodeError:
            raise Invalid('envelope-encoding') from None
        inner = decode(encoded)
        if type(inner) is not dict or type(inner.get('idempotencyKey')) is not str or not inner['idempotencyKey']:
            raise Invalid('envelope-key')
        if mode == 'writer' and (type(rows[0]['key']) is not str or rows[0]['key'] != inner['idempotencyKey']):
            raise Invalid('writer-key')
    return value


def unique_pairs(items):
    value = {}
    for key, item in items:
        if key in value:
            raise Invalid('duplicate-json-key')
        value[key] = item
    return value


def decode(raw):
    try:
        return json.loads(raw.decode('utf-8'), object_pairs_hook=unique_pairs, parse_float=finite_float,
                          parse_constant=lambda _value: (_ for _ in ()).throw(Invalid('nonfinite-json')))
    except (ValueError, UnicodeError, RecursionError):
        raise Invalid('report-json') from None


def finite_float(text):
    value = float(text)
    if not math.isfinite(value):
        raise Invalid('nonfinite-json')
    return value


def identity(row):
    if ('name' in row) == ('id' in row):
        raise Invalid('case-key')
    field = 'name' if 'name' in row else 'id'
    if type(row[field]) is not str or ('engine' in row and type(row['engine']) is not str):
        raise Invalid('case-key')
    return field, row[field], row.get('engine')


def validate_reports(raw_reports):
    if type(raw_reports) not in (list, tuple) or len(raw_reports) != 3:
        raise Invalid('report-sequence')
    values = [validate_report(raw, mode) for raw, mode in zip(raw_reports, MODES)]
    writer, reader = values[1]['reports'][0], values[2]['reports'][0]
    if writer['envelope'] != reader['envelope']:
        raise Invalid('restart-envelope-mismatch')
    envelope = writer['envelope'].encode('utf-8')
    return {'complete': True, 'case_counts': {mode: len(value['reports']) for mode, value in zip(MODES, values)},
            'writer_reader_envelope_equal': True, 'envelope_bytes': len(envelope),
            'envelope_sha256': hashlib.sha256(envelope).hexdigest(),
            'raw_report_sha256': [hashlib.sha256(raw).hexdigest() for raw in raw_reports]}
