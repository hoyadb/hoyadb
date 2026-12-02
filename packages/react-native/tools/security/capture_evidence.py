"""TC-0038 SR-24 supplied-data reader; never admits a compiling JVM."""
from collections import Counter
import hashlib
import json
import re

EVENTS = ('jdk.NativeLibrary', 'jdk.JVMInformation', 'jdk.InitialSystemProperty',
          'jdk.InitialEnvironmentVariable', 'jdk.Shutdown', 'jdk.ProcessStart')
CLASS_LINE = re.compile(r'^\[[0-9]+\.[0-9]+s\]\[([0-9]+)\]\[\s*[0-9]+\s*\] (\S+) source: .+$')
SUMMARY_ROW = re.compile(r'\s*([A-Za-z_$][A-Za-z0-9_$.]*)\s+([0-9]+)\s+([0-9]+)\s*')


def _number(text):
    # Bound untrusted decimal conversion without changing Python's global limit.
    if len(text) > 20:
        return None
    value = int(text)
    return value if value <= (1 << 64) - 1 else None


def _chunks(data, problems):
    chunks = []
    if not data:
        problems.append('jfr-empty')
        return chunks
    offset = 0
    while offset < len(data):
        if len(data) - offset < 68:
            problems.append('jfr-short-header')
            break
        header = data[offset:offset + 68]
        if header[:4] != b'FLR\0':
            problems.append('jfr-magic')
            break
        major, minor = int.from_bytes(header[4:6], 'big'), int.from_bytes(header[6:8], 'big')
        if (major, minor) != (2, 1):
            problems.append('jfr-version')
            break
        size = int.from_bytes(header[8:16], 'big')
        if size < 68 or size > len(data) - offset:
            problems.append('jfr-size')
            break
        if header[64] != 0:
            problems.append('jfr-state')
        chunks.append({'offset': offset, 'bytes': size, 'major': major, 'minor': minor,
                       'start_time_ns': int.from_bytes(header[32:40], 'big'),
                       'duration_ns': int.from_bytes(header[40:48], 'big'),
                       'final': bool(header[67] & 2)})
        offset += size
    if chunks and offset == len(data) and not chunks[-1]['final']:
        problems.append('jfr-final-bit')
    return chunks


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate JSON field')
        result[key] = value
    return result


def _nonfinite(_value):
    raise ValueError('nonfinite JSON value')


def _events(data, problems):
    try:
        decoded = json.loads(data.decode('utf-8'), object_pairs_hook=_unique_pairs,
                             parse_constant=_nonfinite)
    except (ValueError, UnicodeError, RecursionError):
        problems.append('decoder-format')
        return []
    if not isinstance(decoded, dict) or not isinstance(decoded.get('recording'), dict):
        problems.append('decoder-format')
        return []
    events = decoded['recording'].get('events')
    if not isinstance(events, list):
        problems.append('decoder-format')
        return []
    accepted = []
    for event in events:
        if not isinstance(event, dict) or not isinstance(event.get('values'), dict):
            problems.append('decoder-format')
        elif not isinstance(event.get('type'), str) or event['type'] not in EVENTS:
            problems.append('decoder-event-type')
        else:
            accepted.append(event)
    return accepted


def _summary(text, problems):
    rows = {}
    in_table = False
    for line in text.splitlines():
        if re.fullmatch(r'\s*Event Type\s+Count\s+Size \(bytes\)\s*', line):
            if in_table:
                problems.append('summary-format')
            in_table = True
            continue
        if not in_table or not line.strip() or re.fullmatch(r'=+', line.strip()):
            continue
        match = SUMMARY_ROW.fullmatch(line)
        if not match:
            problems.append('summary-format')
            continue
        name, count, _size = match.groups()
        number = _number(count)
        if number is None or _number(_size) is None:
            problems.append('summary-format')
            continue
        if name in rows:
            problems.append('summary-duplicate')
        else:
            rows[name] = number
    if not in_table or not rows:
        problems.append('summary-format')
    return rows


def _positive_pid(value):
    return type(value) is int and value > 0


def read_capture(jfr_bytes, print_json_bytes, summary_text, classlog_text, *, spawned_pid, recording_name):
    """Return consistency facts/problems, not provenance or an admission result.

    The binary walker checks headers only. Event facts rely on the caller's
    supplied decoder output; no binary event decoding or trust binding occurs.
    Raw event values, arbitrary arguments and unparsed lines are never returned.
    """
    problems = []
    facts = {'native_completeness': 'unknown', 'source_linkage': 'unverified',
             'compiling_settings': 'unverified', 'child_linkage': 'unverified'}
    inputs = [('jfr', jfr_bytes, bytes), ('decoder', print_json_bytes, bytes),
              ('summary', summary_text, str), ('class', classlog_text, str)]
    if any(type(value) is not expected for _name, value, expected in inputs):
        return facts, ['input-type']
    facts['input_sha256'] = {name: hashlib.sha256(value if isinstance(value, bytes)
                              else value.encode('utf-8', errors='surrogatepass')).hexdigest()
                             for name, value, _expected in inputs}
    facts['chunks'] = _chunks(jfr_bytes, problems)
    events = _events(print_json_bytes, problems)
    counts = Counter(event['type'] for event in events)
    facts['event_counts'] = {name: counts[name] for name in EVENTS}
    rows = _summary(summary_text, problems)
    facts['nonzero_extra_summary'] = {name: count for name, count in rows.items()
                                      if name not in EVENTS and count}
    for name in EVENTS:
        if name not in rows:
            problems.append('summary-event-missing')
        elif rows[name] != counts[name]:
            problems.append('summary-count-mismatch')
        if name != 'jdk.ProcessStart' and counts[name] == 0:
            problems.append('required-event-missing')
    if not _positive_pid(spawned_pid):
        problems.append('spawned-pid')
    filename = re.fullmatch(r'hotspot-pid-([0-9]+)-id-[0-9]+-[0-9_]+\.jfr', recording_name) if isinstance(recording_name, str) else None
    if filename is None:
        problems.append('recording-name')
    elif _number(filename.group(1)) != spawned_pid:
        problems.append('recording-pid')
    for event in events:
        if event['type'] == 'jdk.JVMInformation':
            pid = event['values'].get('pid')
            if not _positive_pid(pid) or pid != spawned_pid:
                problems.append('jvm-pid')
    object_count, class_count = 0, 0
    for line in classlog_text.splitlines():
        if not line.strip():
            continue
        match = CLASS_LINE.fullmatch(line)
        if not match:
            problems.append('class-line-format')
            continue
        class_count += 1
        pid, class_name = match.groups()
        if _number(pid) != spawned_pid:
            problems.append('class-pid')
        object_count += class_name == 'java.lang.Object'
    if object_count == 0:
        problems.append('object-control-missing')
    facts['object_class_count'] = object_count
    facts['class_line_count'] = class_count
    pid_problems = {'spawned-pid', 'recording-name', 'recording-pid', 'jvm-pid',
                    'class-pid', 'class-line-format', 'decoder-format', 'decoder-event-type'}
    facts['pid_consistent'] = not any(problem in problems for problem in
                                     pid_problems) and counts['jdk.JVMInformation'] > 0 and class_count > 0
    return facts, sorted(set(problems))
