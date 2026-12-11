import hashlib
import tempfile
import unittest
from pathlib import Path

from relay.ingestion import read_project_document, validate_documents
from relay.knowledge import graph_view
from relay.search import search_context
from relay.review import inspect_report
from relay.tracking import track_record
from relay.storage import Storage


class IngestionGraphTests(unittest.TestCase):
    def test_document_ingestion_preserves_text_hash_and_graph(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'spec.md').write_bytes(b'First line\r\nExpiry rule\r\n')
            doc = read_project_document(root, 'spec.md')
            self.assertEqual(doc['sha256'], hashlib.sha256((root / 'spec.md').read_bytes()).hexdigest())
            with Storage(':memory:') as db:
                db.create_task({'id':'task', 'objective':'Implement spec'})
                db.add_report({'id':'r', 'task_id':'task', 'summary':'Read spec', 'documents':[doc]})
                match = search_context(db, query='expiry')['matches']
                self.assertEqual(match[0]['report']['documents'][0]['path'], 'spec.md')
                graph = graph_view(db, 'task')
                self.assertEqual({n['name'] for n in graph['nodes']}, {'Implement spec', 'spec.md'})
                self.assertEqual(graph['edges'][0]['source_report_id'], 'r')
                self.assertEqual(graph['edges'][0]['predicate'], 'INVOLVES')
                review = inspect_report(db, 'r')
                self.assertEqual(review['assertions'][0]['source_report_id'], 'r')
                self.assertEqual(review['fields'][0]['storage'], 'Report.payload (full submitted text)' if review['fields'][0]['field'].startswith('documents[') else 'Report.payload')
                self.assertIn('stored_document_text', {f['code'] for f in review['flags']})
                self.assertEqual(review['review_status'], 'unreviewed')
                db.add_review({'id':'review-1','report_id':'r','decision':'needs_changes','reviewer':'human','reason':'Missing evidence','created_at':'2026-01-01'})
                self.assertEqual(inspect_report(db, 'r')['review_status'], 'needs_changes')
                self.assertEqual(graph_view(db, 'task')['edges'][0]['relay_review']['status'], 'needs_changes')
                self.assertEqual(track_record(db, 'assertion', graph['edges'][0]['id'])['relay_review']['status'], 'needs_changes')
                self.assertIn('payload.documents[0].text', track_record(db, 'report', 'r')['storage']['properties'])
                self.assertEqual(track_record(db, 'review', 'review-1')['report_id'], 'r')
                first = track_record(db, 'report', 'r', limit=2)
                second = track_record(db, 'report', 'r', field_offset=first['storage']['next_field_offset'], limit=2)
                self.assertNotEqual(first['storage']['properties'], second['storage']['properties'])
                self.assertEqual(first['connections_total'], second['connections_total'])
                self.assertEqual(db._find('Report', 'r')['summary'], 'Read spec')
                with self.assertRaises(ValueError):
                    inspect_report(db, 'missing')
            with self.assertRaises(ValueError):
                read_project_document(root, '../outside')
            with self.assertRaises(ValueError):
                validate_documents([{'path':'../outside','text':'x'}])
            with self.assertRaises(ValueError):
                validate_documents([{'path':'spec.md','text':'x','sha256':'wrong'}])


if __name__ == '__main__':
    unittest.main()
