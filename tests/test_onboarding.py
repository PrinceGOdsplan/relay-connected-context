import json
import tempfile
import unittest
from pathlib import Path

from relay.onboarding import configure_agent, detect_agents, _entry, _codex_section
from relay.identities import authenticate


class OnboardingTest(unittest.TestCase):
    def test_legacy_generated_entries_gain_distinct_identities(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / '.codex').mkdir(); (root / '.cursor').mkdir()
            codex = root / '.codex' / 'config.toml'
            cursor = root / '.cursor' / 'mcp.json'
            codex.write_text('model = "existing"\n\n' + _codex_section(tmp, 8912), encoding='utf-8')
            cursor.write_text(json.dumps({'mcpServers':{'relay':_entry(tmp, 8912, 'cursor'), 'other':{'command':'x'}}}), encoding='utf-8')
            codex_result = configure_agent('codex', tmp, 8912)
            cursor_result = configure_agent('cursor', tmp, 8912)
            self.assertNotEqual(codex_result['identity_id'], cursor_result['identity_id'])
            identity_dir = root / '.relay' / 'identities'
            for name, result in [('codex', codex_result), ('cursor', cursor_result)]:
                token = (identity_dir / (result['identity_id'] + '.token')).read_text(encoding='utf-8')
                self.assertEqual(authenticate(root / '.relay', token), {'id':result['identity_id'], 'name':name})
            self.assertIn('model = "existing"', codex.read_text(encoding='utf-8'))
            self.assertEqual(json.loads(cursor.read_text(encoding='utf-8'))['mcpServers']['other'], {'command':'x'})
            self.assertEqual(configure_agent('cursor', tmp, 8912)['identity_id'], cursor_result['identity_id'])
            self.assertEqual(configure_agent('codex', tmp, 8912)['identity_id'], codex_result['identity_id'])
            self.assertTrue(all(item['configuration'] == 'configured' for item in detect_agents(tmp, 8912)[:2]))
            self.assertEqual((root / '.relay' / '.gitignore').read_text(), '*\n')

    def test_cursor_preserves_unrelated_entries_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / '.cursor'
            folder.mkdir()
            path = folder / 'mcp.json'
            path.write_text(json.dumps({'mcpServers': {'another': {'command': 'other'}}, 'extra': True}), encoding='utf-8')
            result = configure_agent('cursor', tmp, 8912)
            before = path.read_text(encoding='utf-8')
            configure_agent('cursor', tmp, 8912)
            config = json.loads(path.read_text(encoding='utf-8'))
            self.assertEqual(before, path.read_text(encoding='utf-8'))
            self.assertEqual(config['mcpServers']['another']['command'], 'other')
            self.assertTrue(config['extra'])
            self.assertEqual(config['mcpServers']['relay']['env']['RELAY_URL'], 'http://127.0.0.1:8912')
            self.assertNotIn('secret-token-value', before)
            self.assertFalse(result['connection_verified'])
            self.assertEqual(detect_agents(tmp, 8912)[1]['configuration'], 'configured')
            with self.assertRaises(ValueError):
                configure_agent('cursor', tmp, 8913)
            self.assertEqual(before, path.read_text(encoding='utf-8'))

    def test_codex_preserves_config_and_conflict(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / '.codex'
            folder.mkdir()
            path = folder / 'config.toml'
            path.write_text('model = "existing"\n', encoding='utf-8')
            configure_agent('codex', tmp)
            before = path.read_text(encoding='utf-8')
            self.assertIn('model = "existing"', before)
            self.assertIn('[mcp_servers.relay]', before)
            configure_agent('codex', tmp)
            self.assertEqual(before, path.read_text(encoding='utf-8'))
            self.assertEqual(detect_agents(tmp)[0]['configuration'], 'configured')
            with self.assertRaises(ValueError):
                configure_agent('codex', tmp, 8000)
            self.assertEqual(before, path.read_text(encoding='utf-8'))

    def test_invalid_config_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / '.cursor'
            folder.mkdir()
            path = folder / 'mcp.json'
            path.write_text('{oops', encoding='utf-8')
            with self.assertRaises(ValueError):
                configure_agent('cursor', tmp)
            self.assertEqual(path.read_text(encoding='utf-8'), '{oops')


if __name__ == '__main__':
    unittest.main()
