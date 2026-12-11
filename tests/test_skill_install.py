import tempfile
import unittest
from pathlib import Path
from relay.skill_install import install_skill


class SkillInstallTest(unittest.TestCase):
    def test_idempotence_and_preserves_other_skill(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = install_skill(tmp, 'codex')
            path = Path(result['path'])
            self.assertIn('report_progress', path.read_text(encoding='utf-8'))
            self.assertTrue(install_skill(tmp, 'codex')['already_present'])
            cursor = install_skill(tmp, 'cursor')
            self.assertTrue(Path(cursor['path']).exists())
            path.write_text('user customized', encoding='utf-8')
            with self.assertRaises(ValueError):
                install_skill(tmp, 'codex')
            self.assertEqual(path.read_text(encoding='utf-8'), 'user customized')


if __name__ == '__main__':
    unittest.main()
