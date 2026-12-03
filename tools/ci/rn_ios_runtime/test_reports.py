import copy
import json
import unittest
import report_validator as v


def encode(value):
    return json.dumps(value, ensure_ascii=False).encode()


def fixture():
    envelope = '{"idempotencyKey":"owned-key","label":"東京\\u0000🌿","integer":9223372036854775807}'
    rows = [v.expected_all(), [{'name': v.WRITER, 'ok': True, 'key': 'owned-key', 'envelope': envelope}],
            [{'name': v.READER, 'ok': True, 'envelope': envelope}]]
    return [{'platform': 'ios', 'mode': mode, 'hermes': True, 'reports': report, 'failed': 0}
            for mode, report in zip(('all', 'writer', 'reader'), rows)]


class ReportTests(unittest.TestCase):
    def check(self, values):
        return v.validate_reports([encode(value) for value in values])

    def test_exact_fifty_one_cases_and_separate_persistence_pair_succeed(self):
        values = fixture(); result = self.check(values)
        self.assertTrue(result['complete'])
        self.assertEqual(result['case_counts'], {'all': 51, 'writer': 1, 'reader': 1})
        self.assertEqual(len(v.CONFORMANCE), 16)
        self.assertEqual(len(v.WALKTHROUGH), 15)
        self.assertTrue(result['writer_reader_envelope_equal'])
        self.assertEqual(result['envelope_bytes'], len(values[1]['reports'][0]['envelope'].encode()))

    def test_missing_duplicate_extra_outer_reports_or_wrong_mode_order_reject(self):
        values = fixture()
        for bad in [values[:-1], values + [values[-1]], [values[0], values[1], values[1]], list(reversed(values))]:
            with self.subTest(count=len(bad)):
                with self.assertRaises(v.Invalid): self.check(bad)

    def test_wrong_platform_nonhermes_unknown_mode_and_nonboolean_flags_reject(self):
        for field, value in [('platform', 'android'), ('hermes', False), ('hermes', 1), ('mode', 'unknown'), ('failed', False)]:
            values = fixture(); values[0][field] = value
            with self.subTest(field=field, value=value):
                with self.assertRaises(v.Invalid): self.check(values)

    def test_every_missing_extra_duplicate_case_or_wrong_engine_rejects(self):
        for mode_index in range(3):
            for change in ['missing', 'extra', 'duplicate', 'engine']:
                values = fixture(); rows = values[mode_index]['reports']
                if change == 'missing': rows.pop()
                elif change == 'extra': rows.append({'name': 'unexpected', 'ok': True})
                elif change == 'duplicate':
                    if len(rows) == 1: rows.append(copy.deepcopy(rows[0]))
                    else: rows[-1] = copy.deepcopy(rows[0])
                else: rows[0]['engine'] = 'native-memory'
                with self.subTest(mode_index=mode_index, change=change):
                    with self.assertRaises(v.Invalid): self.check(values)

    def test_failures_failed_count_mismatch_and_error_fields_never_succeed(self):
        for change in ['failure', 'false-zero', 'false-string', 'count-only', 'error-on-true', 'stack-on-true']:
            values = fixture(); row = values[0]['reports'][0]
            if change == 'failure': row['ok'] = False; values[0]['failed'] = 1
            if change == 'false-zero': row['ok'] = False
            if change == 'false-string': row['ok'] = 'true'
            if change == 'count-only': values[0]['failed'] = 1
            if change == 'error-on-true': row['error'] = 'LOCAL PRIVATE SENTINEL'
            if change == 'stack-on-true': row['stack'] = 'LOCAL PRIVATE SENTINEL'
            with self.subTest(change=change):
                with self.assertRaises(v.Invalid) as caught: self.check(values)
                self.assertNotIn('SENTINEL', str(caught.exception))

    def test_walkthrough_extras_and_authored_migration_identity_are_exact(self):
        for identifier in ['TC16.2', 'TC16.8', 'TC17.8', 'TC17.2']:
            values = fixture(); row = next(row for row in values[0]['reports'] if row.get('id') == identifier)
            row['id'] = 'walkthrough'
            with self.subTest(identifier=identifier):
                with self.assertRaises(v.Invalid): self.check(values)
        values = fixture(); row = next(row for row in values[0]['reports'] if row.get('id') == 'TC16.8')
        row['command_id'] = 'changed'
        with self.assertRaises(v.Invalid): self.check(values)

    def test_reader_requires_exact_original_envelope_not_canonical_equivalence(self):
        for change in ['whitespace', 'value', 'key']:
            values = fixture()
            if change == 'whitespace': values[2]['reports'][0]['envelope'] += ' '
            if change == 'value': values[2]['reports'][0]['envelope'] = values[2]['reports'][0]['envelope'].replace('東京', 'changed')
            if change == 'key': values[1]['reports'][0]['key'] = 'wrong'
            with self.subTest(change=change):
                with self.assertRaises(v.Invalid): self.check(values)

    def test_duplicate_json_keys_nonfinite_invalid_utf8_or_trailing_bytes_reject(self):
        good = [encode(value) for value in fixture()]
        for raw in [good[0].replace(b'"failed": 0', b'"failed": 0, "failed": 0'),
                    good[0].replace(b'"failed": 0', b'"failed": NaN'), b'\xff', good[0] + b'{}']:
            with self.assertRaises(v.Invalid): v.validate_reports([raw, *good[1:]])

    def test_size_extra_top_fields_and_bad_envelope_json_reject(self):
        values = fixture(); values[0]['extra'] = True
        with self.assertRaises(v.Invalid): self.check(values)
        values = fixture(); values[1]['reports'][0]['envelope'] = '{bad'
        with self.assertRaises(v.Invalid): self.check(values)
        with self.assertRaises(v.Invalid): v.validate_report(b' ' * (v.MAX_BODY + 1), 'all')

    def test_numeric_overflow_in_inner_envelope_is_not_finite_json(self):
        values = fixture()
        for value in values[1:]: value['reports'][0]['envelope'] = '{"idempotencyKey":"owned-key","n":1e1000}'
        with self.assertRaises(v.Invalid): self.check(values)


if __name__ == '__main__': unittest.main(verbosity=2)
