import subprocess
import tempfile
import unittest
from pathlib import Path

from relay.git_context import compare_snapshots, snapshot
from relay.handoff import build_handoff


class GitHandoffTests(unittest.TestCase):
    def test_snapshot_and_dirty_warning(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            (root / "a space.txt").write_text("one", encoding="utf-8")
            before = snapshot(root)
            self.assertTrue(before["dirty"])
            self.assertEqual(before["changes"][0]["path"], "a space.txt")
            (root / "a space.txt").write_text("two", encoding="utf-8")
            after = snapshot(root)
            self.assertTrue(any("contents" in warning for warning in compare_snapshots(before, after)))
            self.assertNotEqual(before['changes'][0]['sha256'], after['changes'][0]['sha256'])
            (root / '.env').write_text('SECRET=abc', encoding='utf-8')
            sensitive = next(x for x in snapshot(root)['changes'] if x['path'] == '.env')
            self.assertNotIn('sha256', sensitive)
            self.assertEqual(sensitive['fingerprint_unavailable'], 'sensitive filename')

    def test_handoff_labels_sources_and_missing_evidence(self):
        result = build_handoff(
            {"id": "task-1", "objective": "Fix login", "status": "active"},
            [{"id": "r1", "summary": "One test fails", "blockers": ["expired token"]}],
            [{"id": "obs1", "snapshot": {"branch": "main", "commit": "abc", "dirty": True,
                                           "changes": [{"status": " M", "path": "auth.py"}]}}],
        )
        self.assertIn("Report r1", result)
        self.assertIn("expired token", result)
        self.assertIn("Observation obs1", result)
        self.assertIn("auth.py", result)
        self.assertIn("do not identify who", result)
        self.assertEqual(result, build_handoff(
            {"id": "task-1", "objective": "Fix login", "status": "active"},
            [{"id": "r1", "summary": "One test fails", "blockers": ["expired token"]}],
            [{"id": "obs1", "snapshot": {"branch": "main", "commit": "abc", "dirty": True,
                                           "changes": [{"status": " M", "path": "auth.py"}]}}],
        ))

    def test_budget_and_omissions_are_explicit(self):
        reports = [{'id': f'r{i}', 'summary': 'x' * 1000} for i in range(12)]
        output = build_handoff({'id': 't', 'objective': 'test'}, reports, [], max_chars=2048)
        self.assertLessEqual(len(output), 2048)
        self.assertIn('older report(s) omitted', output)
        self.assertIn('r11', output)
        self.assertIn('untrusted task evidence', output)
        self.assertIn('omitted to fit', output)


if __name__ == "__main__":
    unittest.main()
