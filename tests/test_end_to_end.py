import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen


class EndToEnd(unittest.TestCase):
    def test_background_service_lifecycle(self):
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(['git', 'init', '-q', tmp], check=True)
            with socket.socket() as s:
                s.bind(('127.0.0.1', 0))
                port = s.getsockname()[1]
            base = [sys.executable, '-m', 'relay', '--repo', tmp, '--port', str(port)]
            try:
                subprocess.run(base + ['up'], check=True, capture_output=True, timeout=20)
                status = subprocess.run(base + ['status'], check=True, capture_output=True, text=True, timeout=10)
                self.assertEqual(json.loads(status.stdout)['tasks'], [])
            finally:
                subprocess.run(base + ['down'], check=False, capture_output=True, timeout=10)
            time.sleep(.3)

    def test_real_service_persists_handoff(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            subprocess.run(['git', 'init', '-q', str(repo)], check=True)
            with socket.socket() as s:
                s.bind(('127.0.0.1', 0))
                port = s.getsockname()[1]
            proc = subprocess.Popen([sys.executable, '-m', 'relay', '--repo', str(repo), '--port', str(port), 'serve'], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            try:
                token = repo / '.relay' / 'token'
                for _ in range(100):
                    if token.exists():
                        try:
                            self.request(port, token, '/health')
                            break
                        except (URLError, OSError):
                            pass
                    if proc.poll() is not None:
                        self.fail(proc.stderr.read().decode(errors='replace'))
                    time.sleep(.05)
                task = self.request(port, token, '/task', {'objective': 'Fix login'})
                dependency = self.request(port, token, '/task', {'objective': 'Email service'})
                with urlopen(f'http://127.0.0.1:{port}/dashboard', timeout=5) as response:
                    self.assertEqual(response.status, 200)
                    self.assertIn(b'Shared direction', response.read())
                direction = self.request(port, token, '/direction', {'task_id': task['id'], 'vision': 'Secure login', 'plan': ['Fix token expiry'], 'constraints': ['Keep compatibility']})
                (repo / 'auth.py').write_text('pass\n', encoding='utf-8')
                body = {'id': 'report-1', 'task_id': task['id'], 'summary': 'Need review', 'blockers': ['Test fails'], 'changed_files': ['auth.py']}
                report = self.request(port, token, '/report', body)
                self.assertEqual(report, self.request(port, token, '/report', body))
                status = self.request(port, token, '/status')
                self.assertEqual(status['tasks'][0]['report_count'], 1)
                self.request(port, token, '/report', {'task_id':task['id'], 'summary':'Use email service',
                    'knowledge':{'entities':[{'ref':'dep','type':'task','id':dependency['id']}],
                                 'relations':[{'subject':'task','predicate':'DEPENDS_ON','object':'dep'}]}})
                connected = self.request(port, token, '/related?task_id=' + task['id'])
                self.assertTrue(any(x['entity']['id'] == dependency['id'] for x in connected['matches']))
                handoff = self.request(port, token, '/handoff', {'task_id': task['id']})
                self.assertIn('Test fails', handoff['markdown'])
                self.assertIn('Secure login', handoff['markdown'])
                self.assertIn(direction['id'], handoff['direction_ids'])
                self.assertIn('Email service', handoff['markdown'])
                self.assertTrue(handoff['related_assertion_ids'])
                self.assertIn('auth.py', handoff['markdown'])
                self.assertIn(report['id'], handoff['markdown'])
                self.assertNotIn('.relay/token', handoff['markdown'])
                self.request(port, token, '/review', {'report_id':report['id'], 'decision':'rejected', 'reviewer':'tester', 'reason':'Unsupported'})
                context = self.request(port, token, '/context?task_id=' + task['id'])
                self.assertEqual(context['reports'][0]['relay_review']['status'], 'rejected')
                self.assertEqual(context['handoffs'][0]['current_reviews'][report['id']]['status'], 'rejected')
                found = self.request(port, token, '/search?query=Need+review')
                self.assertEqual(found['matches'][0]['record']['relay_review']['reason'], 'Unsupported')
                source = self.request(port, token, '/report?report_id=' + report['id'])
                self.assertEqual(source['relay_review']['status'], 'rejected')
                tracked = self.request(port, token, '/track?type=direction&id=' + direction['id'])
                self.assertIn('payload.vision', tracked['storage']['properties'])
                fetched = self.request(port, token, '/handoff?handoff_id=' + handoff['id'])
                self.assertEqual(fetched['id'], handoff['id'])
                self.assertEqual(fetched['current_reviews'][report['id']]['status'], 'rejected')
                self.assertIn('Unsupported', fetched['markdown'])
                identity = self.request(port, token, '/identity', {'name':'Agent Alpha'})
                agent_token = Path(identity['token_file'])
                authored = self.request(port, agent_token, '/report', {'task_id':task['id'], 'summary':'Identified', 'agent':'spoofed'})
                self.assertEqual(authored['agent'], 'Agent Alpha')
                self.assertEqual(authored['identity_id'], identity['id'])
                self.request(port, token, '/policy', {'review_policy':'require_explicit'})
                filtered = self.request(port, token, '/context?task_id=' + task['id'])
                self.assertNotIn(report['id'], [r['id'] for r in filtered['reports']])
                unfiltered = self.request(port, token, '/context?task_id=' + task['id'] + '&include_rejected=1')
                self.assertIn(report['id'], [r['id'] for r in unfiltered['reports']])
                self.assertEqual(self.request(port, token, '/search?query=Need+review')['matches'], [])
                with self.assertRaises(Exception):
                    self.request(port, token, '/handoff?handoff_id=' + handoff['id'])
                self.assertIn(report['id'], self.request(port, token, '/handoff?handoff_id=' + handoff['id'] + '&include_rejected=1')['current_reviews'])
                with self.assertRaises(Exception):
                    self.request(port, agent_token, '/policy', {'review_policy':'warn'})
                self.request(port, token, '/policy', {'review_policy':'warn'})
                self.request(port, token, '/identity/revoke', {'id':identity['id']})
                with self.assertRaises(Exception):
                    self.request(port, agent_token, '/health')
            finally:
                proc.terminate()
                proc.communicate(timeout=10)
            # Real store reopened after service exits.
            from relay.storage import Storage
            with Storage(str(repo / '.relay' / 'graph')) as db:
                self.assertEqual(db.get_handoff(handoff['id'])['id'], handoff['id'])

    @staticmethod
    def request(port, token, path, payload=None):
        req = Request(f'http://127.0.0.1:{port}{path}',
                      data=json.dumps(payload).encode() if payload is not None else None,
                      headers={'Authorization': 'Bearer ' + token.read_text().strip(), 'Content-Type': 'application/json'})
        with urlopen(req, timeout=5) as response:
            return json.load(response)


if __name__ == '__main__':
    unittest.main()
