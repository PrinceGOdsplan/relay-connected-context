import hashlib
import tempfile
import unittest
from pathlib import Path

from relay.recovery import candidates
from relay.review import inspect_report, enrich_handoff
from relay.storage import Storage
from relay.tracking import track_record


class ReviewUpgradeTests(unittest.TestCase):
    def test_review_flags_and_explicit_source_recovery(self):
        with tempfile.TemporaryDirectory() as tmp, Storage(':memory:') as db:
            root = Path(tmp)
            (root / 'spec.txt').write_text('new version', encoding='utf-8')
            db.create_task({'id':'t', 'objective':'test', 'project':str(root)})
            doc = {'path':'spec.txt', 'text':'old version', 'sha256':hashlib.sha256(b'old version').hexdigest()}
            db.add_report({'id':'r1', 'task_id':'t', 'summary':'Same', 'documents':[doc]})
            db.add_report({'id':'r2', 'task_id':'t', 'summary':'same'})
            flags = {x['code'] for x in inspect_report(db, 'r1')['flags']}
            self.assertIn('duplicate_summary', flags)
            self.assertIn('source_file_changed', flags)
            db.save_handoff({'id':'h', 'task_id':'t', 'markdown':'Source: r1', 'snapshot':{}})
            self.assertEqual(candidates(db, 'h')['candidates'][0]['report_id'], 'r1')
            self.assertEqual(enrich_handoff(db, db.get_handoff('h'))['current_reviews'], {})
            db.add_recovery({'id':'rec', 'handoff_id':'h', 'report_id':'r1', 'confirmed_by':'tester'})
            self.assertIn('r1', enrich_handoff(db, db.get_handoff('h'))['current_reviews'])
            self.assertEqual(track_record(db, 'recovery', 'rec')['report_id'], 'r1')

    def test_pagination_includes_every_field(self):
        with Storage(':memory:') as db:
            db.create_task({'id':'t', 'objective':'test'})
            db.add_report({'id':'r', 'task_id':'t', 'summary':'x', 'extra':[str(i) for i in range(530)]})
            first = track_record(db, 'report', 'r', limit=100)
            self.assertGreater(first['storage']['fields_total'], 530)
            last = track_record(db, 'report', 'r', field_offset=500, limit=100)
            self.assertIn('payload.extra[529]', last['storage']['properties'])
            stable = track_record(db, 'report', 'r', field_offset=100, limit=100, snapshot=first['snapshot'])
            self.assertEqual(stable['snapshot'], first['snapshot'])
            db.add_review({'id':'rv','report_id':'r','decision':'approved','reviewer':'test','reason':'checked'})
            with self.assertRaisesRegex(ValueError, 'changed'):
                track_record(db, 'report', 'r', field_offset=100, limit=100, snapshot=first['snapshot'])


if __name__ == '__main__': unittest.main()
