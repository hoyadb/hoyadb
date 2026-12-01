"""AVD target regression fixtures; these tests do not establish device boot."""
from pathlib import Path
import tempfile
import unittest

import emulator_target_control as control


class TargetMetadata(unittest.TestCase):
    def metadata(self, ini, config):
        with tempfile.TemporaryDirectory() as directory:
            user = Path(directory)
            avds = user / 'avd'
            (avds / (control.runner.AVD + '.avd')).mkdir(parents=True)
            (avds / (control.runner.AVD + '.ini')).write_text(ini)
            (avds / (control.runner.AVD + '.avd/config.ini')).write_text(config)
            return control.avd_metadata(user)

    def test_bad_sibling_target_cannot_hide_behind_correct_config_target(self):
        data = self.metadata('target=android-0\n', 'target=android-37.0\n')
        self.assertEqual(data['ini_target'], 'android-0')
        with self.assertRaisesRegex(ValueError, 'sibling target'):
            control.validate_target(data)

    def test_correct_dotted_target_is_accepted_without_rewriting(self):
        data = self.metadata('target=android-37.0\n', 'target=android-37.0\n')
        control.validate_target(data)
        self.assertEqual(data['config_target'], 'android-37.0')

    def test_missing_or_conflicting_target_is_rejected(self):
        for ini, config in [('path=owned\n', ''), ('target=android-37.0\n', 'target=android-0\n')]:
            with self.subTest(ini=ini, config=config), self.assertRaises(ValueError):
                control.validate_target(self.metadata(ini, config))


if __name__ == '__main__':
    unittest.main()
