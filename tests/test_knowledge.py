import tempfile
import json
import unittest
from pathlib import Path
from relay.knowledge import find_entities, related_context
from relay.storage import Storage


class KnowledgeGraphTest(unittest.TestCase):
    def test_multi_hop_provenance_matching_and_persistence(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'graph'
            with Storage(path) as db:
                db.create_task({'id':'reset', 'objective':'Password reset'})
                db.create_task({'id':'mail', 'objective':'Email service'})
                db.create_task({'id':'unrelated', 'objective':'Unrelated'})
                db.add_report({'id':'r1', 'task_id':'reset', 'agent':'codex', 'summary':'Depends on email', 'changed_files':['src/token.py'],
                    'knowledge':{'entities':[{'ref':'mail', 'type':'task', 'id':'mail'}, {'ref':'rule', 'type':'rule', 'name':'Expiry tokens'}, {'ref':'file','type':'file','name':'src/token.py'}],
                                 'relations':[{'subject':'task','predicate':'DEPENDS_ON','object':'mail'}, {'subject':'task','predicate':'GOVERNED_BY','object':'rule'}]}})
                db.add_report({'id':'r2', 'task_id':'mail', 'agent':'cursor', 'summary':'Token rule established', 'decisions':['Use UTC'],
                    'knowledge':{'entities':[{'ref':'rule', 'type':'rule', 'name':'expiry tokens'}, {'ref':'decision','type':'decision','name':'Use UTC'}],
                                 'relations':[{'subject':'rule','predicate':'SUPPORTS','object':'decision'}]}})
                db.add_report({'id':'r3', 'task_id':'unrelated', 'summary':'Isolated', 'decisions':['Do not include']})
                # File references and explicitly named file resolve to one node.
                rows = list(db.db.execute("MATCH (e:KnowledgeEntity {kind:'file'}) RETURN e.id AS id"))
                self.assertEqual(len(rows), 1)
                entities = find_entities(db, 'expiry', 'rule')['matches']
                self.assertEqual(entities[0]['match'], 'candidate')
                exact = find_entities(db, 'EXPIRY TOKENS', 'rule')['matches'][0]
                self.assertEqual(exact['match'], 'exact')
                self.assertEqual(find_entities(db, 'SRC/TOKEN.PY', 'file')['matches'][0]['match'], 'candidate')
                db.add_report({'id':'by-id','task_id':'mail', 'knowledge':{'entities':[{'ref':'existing','type':'rule','id':exact['id']}], 'relations':[{'subject':'task','predicate':'GOVERNED_BY','object':'existing'}]}})
                with self.assertRaises(ValueError):
                    db.add_report({'id':'bad', 'task_id':'reset', 'knowledge':{'relations':[{'subject':'task','predicate':'DEPENDS_ON','object':'missing'}]}})
                self.assertIsNone(db._find('Report', 'bad'))
            with Storage(path) as db:
                one = related_context(db, 'reset', depth=1)
                self.assertTrue(any(m['entity'].get('name') == 'Email service' for m in one['matches']))
                self.assertFalse(any(m['entity'].get('name') == 'Use UTC' for m in one['matches']))
                two = related_context(db, 'reset', depth=2)
                hit = next(m for m in two['matches'] if m['entity'].get('name') == 'Use UTC')
                self.assertEqual(len(hit['path']), 2)
                self.assertEqual([hop['assertion']['source_report_id'] for hop in hit['path']], ['r1','r2'])
                self.assertFalse(any(m['entity'].get('name') == 'Do not include' for m in two['matches']))
                self.assertTrue(related_context(db, 'reset', depth=2, limit=1)['truncated'])

    def test_no_fuzzy_matching_or_missing_task(self):
        with Storage(':memory:') as db:
            db.create_task({'id':'t','objective':'Task'})
            with self.assertRaises(ValueError):
                db.add_report({'id':'bad','task_id':'t','knowledge':{'entities':[{'ref':'x','type':'task','id':'does-not-exist'}]}})
            self.assertEqual(db.task_context('t')['reports'], [])
            with self.assertRaises(ValueError):
                related_context(db, 't', depth=4)

    def test_index_legacy_reports_is_repeatable(self):
        with Storage(':memory:') as db:
            db.create_task({'id':'t', 'objective':'Task'})
            payload = json.dumps({'id':'old','task_id':'t','summary':'Earlier','changed_files':['app.py']})
            db.db.execute('MATCH (t:Task {id:$id}) CREATE (t)-[:HAS_REPORT]->(:Report {id:$report_id, payload:$payload})', {'id':'t','report_id':'old','payload':payload})
            self.assertEqual(db.index_existing_reports()['indexed'], 1)
            self.assertEqual(db.index_existing_reports()['already_indexed'], 1)
            self.assertEqual(len(related_context(db, 't')['matches']), 1)


if __name__ == '__main__':
    unittest.main()
