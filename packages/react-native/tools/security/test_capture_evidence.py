#!/usr/bin/env python3
"""SR-24 pure synthetic controls; no JVM, decoder, files, network or subprocess."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_evidence as C  # noqa: E402

SECRET = 'capture-private-value-7f3a'
PID = 123
NAME = 'hotspot-pid-123-id-1-2026_12_02_23_19_35.jfr'
TYPES = ['jdk.NativeLibrary', 'jdk.JVMInformation', 'jdk.InitialSystemProperty',
         'jdk.InitialEnvironmentVariable', 'jdk.Shutdown', 'jdk.ProcessStart']


def chunk(size=68, final=True, start=1000, duration=20):
    value = bytearray(size)
    value[:4] = b'FLR\0'
    value[4:6] = (2).to_bytes(2, 'big')
    value[6:8] = (1).to_bytes(2, 'big')
    value[8:16] = size.to_bytes(8, 'big')
    value[32:40] = start.to_bytes(8, 'big')
    value[40:48] = duration.to_bytes(8, 'big')
    value[67] = 3 if final else 1
    return bytes(value)


def events():
    return [{'type': name, 'values': values} for name, values in [
        (TYPES[0], {'name': SECRET, 'baseAddress': 100, 'topAddress': 0}),
        (TYPES[1], {'pid': PID, 'jvmArguments': SECRET}),
        (TYPES[2], {'key': 'synthetic.property', 'value': SECRET}),
        (TYPES[3], {'key': 'SYNTHETIC_ENV', 'value': SECRET}),
        (TYPES[4], {'reason': SECRET, 'stackTrace': None}),
    ]]


def summary(values=None):
    values = events() if values is None else values
    counts = {name: sum(event['type'] == name for event in values) for name in TYPES}
    return '\n Version: 2.1\n Event Type Count Size (bytes)\n==========\n' + '\n'.join(
        f' {name} {count} {count * 10}' for name, count in counts.items()) + '\n jdk.Metadata 1 50\n jdk.CheckPoint 2 20\n'


def read(binary=None, values=None, summary_value=None, classlog=None, pid=PID, name=NAME, raw_json=None):
    values = events() if values is None else values
    return C.read_capture(chunk() if binary is None else binary,
                          json.dumps({'recording': {'events': values}}).encode() if raw_json is None else raw_json,
                          summary(values) if summary_value is None else summary_value,
                          f'[0.010s][{PID}][9219   ] java.lang.Object source: {SECRET}\n' if classlog is None else classlog,
                          spawned_pid=pid, recording_name=name)


class CaptureReader(unittest.TestCase):
    def problem(self, code, **changes):
        facts, problems = read(**changes)
        self.assertIn(code, problems)
        self.assertNotIn(SECRET, repr((facts, problems)))
        self.assertEqual(facts['native_completeness'], 'unknown')

    def test_valid_single_chunk_and_controls_remain_partial(self):
        facts, problems = read()
        self.assertEqual(problems, [])
        self.assertEqual(facts['chunks'], [{'offset': 0, 'bytes': 68, 'major': 2, 'minor': 1,
                                          'start_time_ns': 1000, 'duration_ns': 20, 'final': True}])
        self.assertEqual(facts['event_counts'], {name: int(name != 'jdk.ProcessStart') for name in TYPES})
        self.assertEqual(facts['nonzero_extra_summary'], {'jdk.Metadata': 1, 'jdk.CheckPoint': 2})
        self.assertEqual(facts['object_class_count'], 1)
        self.assertTrue(facts['pid_consistent'])
        self.assertEqual(facts['native_completeness'], 'unknown')
        self.assertEqual(facts['source_linkage'], 'unverified')
        self.assertEqual(facts['compiling_settings'], 'unverified')
        self.assertEqual(facts['child_linkage'], 'unverified')
        self.assertNotIn('capture', facts)
        self.assertNotIn(SECRET, repr((facts, problems)))

    def test_multiple_chunks_cover_exact_bytes(self):
        facts, problems = read(binary=chunk(80, False) + chunk(90, True, 1020, 30))
        self.assertEqual(problems, [])
        self.assertEqual([item['offset'] for item in facts['chunks']], [0, 80])
        self.assertEqual([item['bytes'] for item in facts['chunks']], [80, 90])
        self.assertEqual(facts['chunks'][1]['duration_ns'], 30)

    def test_malformed_binary_cases(self):
        self.problem('jfr-empty', binary=b'')
        self.problem('jfr-short-header', binary=b'FLR\0')
        value = bytearray(chunk()); value[:4] = b'BAD!'
        self.problem('jfr-magic', binary=bytes(value))
        for offset, code, replacement in [(4, 'jfr-version', b'\0\3'), (8, 'jfr-size', (67).to_bytes(8, 'big')),
                                           (8, 'jfr-size', (80).to_bytes(8, 'big')), (64, 'jfr-state', b'\1')]:
            value = bytearray(chunk()); value[offset:offset + len(replacement)] = replacement
            self.problem(code, binary=bytes(value))
        self.problem('jfr-short-header', binary=chunk() + b'x')
        self.problem('jfr-final-bit', binary=chunk(final=False))

    def test_all_pid_sources_and_boolean_pid(self):
        self.problem('spawned-pid', pid=True)
        self.problem('spawned-pid', pid=0)
        self.problem('recording-pid', name=NAME.replace('123', '124'))
        self.problem('recording-name', name=SECRET)
        values = events(); values[1]['values']['pid'] = 124
        self.problem('jvm-pid', values=values)
        values[1]['values']['pid'] = True
        self.problem('jvm-pid', values=values)
        self.problem('class-pid', classlog='[0.010s][124][4] java.lang.Object source: local\n')
        # A second contradictory JVM or line cannot be hidden behind a good one.
        values = events() + [{'type': TYPES[1], 'values': {'pid': 124}}]
        self.problem('jvm-pid', values=values)
        self.problem('class-pid', classlog='[0.010s][123][4] java.lang.Object source: local\n[0.011s][124][4] java.lang.String source: local\n')

    def test_class_positive_control_is_a_parsed_entry(self):
        self.problem('class-line-format', classlog='unrelated java.lang.Object ' + SECRET)
        self.problem('object-control-missing', classlog='[0.010s][123][4] java.lang.String source: java.lang.Object\n')
        self.problem('object-control-missing', classlog='')
        facts, problems = read(classlog='[0.010s][123][4] java.lang.Object source: local\n' + SECRET)
        self.assertIn('class-line-format', problems)
        self.assertFalse(facts['pid_consistent'], 'an unparsed line leaves its PID unknown')

    def test_required_events_and_count_mismatch(self):
        for name in TYPES[:-1]:
            with self.subTest(event=name):
                self.problem('required-event-missing', values=[item for item in events() if item['type'] != name])
        self.problem('summary-count-mismatch', summary_value=summary().replace('jdk.Shutdown 1 10', 'jdk.Shutdown 0 0'))
        self.problem('summary-event-missing', summary_value=summary().replace(' jdk.ProcessStart 0 0\n', ''))

    def test_decoder_structures_duplicates_and_private_failure_text(self):
        for value in [b'not-json-' + SECRET.encode(), b'[]', b'{}', b'{"recording":{"events":{}}}',
                      b'{"recording":{"events":[],"events":[]}}', b'{"recording":{"events":[null]}}',
                      b'{"recording":{"events":[{"type":"jdk.Shutdown","values":null}]}}']:
            with self.subTest(shape=value[:15]):
                self.problem('decoder-format', raw_json=value)
        values = events() + [{'type': SECRET, 'values': {}}]
        self.problem('decoder-event-type', values=values)

    def test_summary_rejects_duplicate_or_malformed_rows(self):
        self.problem('summary-duplicate', summary_value=summary() + 'jdk.Shutdown 1 10\n')
        self.problem('summary-format', summary_value=summary() + SECRET + '\n')
        self.problem('summary-format', summary_value='')
        self.problem('summary-format', summary_value=summary().replace('jdk.Shutdown 1 10', 'jdk.Shutdown -1 10'))

    def test_oversized_numeric_fields_return_problems_without_raising(self):
        digits = '9' * 5000
        for code, changes in [
            ('summary-format', {'summary_value': summary().replace('jdk.Shutdown 1 10', 'jdk.Shutdown ' + digits + ' 10')}),
            ('recording-pid', {'name': NAME.replace('123', digits)}),
            ('class-pid', {'classlog': '[0.010s][' + digits + '][4] java.lang.Object source: local\n'}),
        ]:
            with self.subTest(field=code):
                self.problem(code, **changes)

    def test_noncanonical_input_types_are_rejected_without_echo(self):
        inputs = {'jfr_bytes': chunk(), 'print_json_bytes': b'{}', 'summary_text': summary(),
                  'classlog_text': '', 'spawned_pid': PID, 'recording_name': NAME}
        for field in ['jfr_bytes', 'print_json_bytes', 'summary_text', 'classlog_text']:
            with self.subTest(field=field):
                changed = dict(inputs)
                changed[field] = {'private': SECRET}
                facts, problems = C.read_capture(**changed)
                self.assertEqual(problems, ['input-type'])
                self.assertEqual(facts['native_completeness'], 'unknown')
                self.assertNotIn(SECRET, repr((facts, problems)))


if __name__ == '__main__':
    unittest.main()
