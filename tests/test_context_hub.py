import json
import tempfile
import unittest
from pathlib import Path

from relay.context_hub import export_context, timeline
from relay.onboarding import configure_agent, generic_config
from relay.search import search_context
from relay.storage import Storage


class ContextHubTest(unittest.TestCase):
    def test_timeline_export_and_scope(self):
        with Storage(':memory:') as db:
            for task_id in ('one', 'two'):
                db.create_task({'id': task_id, 'objective': task_id, 'project': 'repo', 'created_at': '2026-01-01'})
            db.add_direction({'id':'d1','task_id':'one','vision':'Preserve login','plan':['Test'], 'created_at':'2026-01-02'})
            db.add_report({'id':'r1','task_id':'one','summary':'Auth work','decisions':['Use UTC'],'created_at':'2026-01-03'})
            db.add_report({'id':'r2','task_id':'two','summary':'Unrelated','created_at':'2026-01-04'})
            events = timeline(db, 'one')['events']
            self.assertEqual([e['kind'] for e in events], ['report','direction','task'])
            self.assertEqual(events[0]['source'], 'reported')
            self.assertEqual(timeline(db, limit=1)['total'], 5)
            self.assertTrue(timeline(db, limit=1)['truncated'])
            exported = export_context(db, 'one')
            self.assertIn('Preserve login', exported)
            self.assertIn('Use UTC', exported)
            self.assertNotIn('Unrelated', exported)
            self.assertEqual(json.loads(export_context(db, 'one', 'json'))['contexts'][0]['task']['id'], 'one')
            self.assertEqual(search_context(db, query='preserve')['matches'][0]['source'], 'direction')
            with self.assertRaises(ValueError):
                export_context(db, 'missing')

    def test_claude_and_generic_do_not_overwrite(self):
        with tempfile.TemporaryDirectory() as repo:
            path = Path(repo) / '.mcp.json'
            path.write_text('{"mcpServers":{"existing":{"command":"x"}}}', encoding='utf-8')
            configured = configure_agent('claude', repo, 23456)
            data = json.loads(path.read_text(encoding='utf-8'))
            self.assertIn('existing', data['mcpServers'])
            self.assertEqual(data['mcpServers']['relay']['env']['RELAY_AGENT'], 'claude')
            self.assertTrue(configured['configured'])
            self.assertEqual(generic_config(repo, 23456)['mcpServers']['relay']['env']['RELAY_AGENT'], 'generic')


if __name__ == '__main__':
    unittest.main()
