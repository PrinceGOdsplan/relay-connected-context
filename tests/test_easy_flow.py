"""Fresh repository integration test of the public easy CLI and MCP workflow."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest


SOURCE_ROOT = str(Path(__file__).resolve().parents[1])


def unused_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


class EasyFlowTests(unittest.TestCase):
    def test_fresh_project_auto_start_handoff_and_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            subprocess.run(['git', 'init', '-q', str(root)], check=True)
            port = unused_port()
            env = dict(os.environ)
            env['PYTHONPATH'] = SOURCE_ROOT + os.pathsep + env.get('PYTHONPATH', '')
            base = [sys.executable, '-m', 'relay', '--repo', str(root), '--port', str(port)]

            def run(*args, success=True):
                process = subprocess.run(base + list(args), input='', text=True, env=env,
                                         capture_output=True, timeout=30)
                if success:
                    self.assertEqual(process.returncode, 0,
                                     f"{' '.join(args)} failed:\n{process.stdout}\n{process.stderr}")
                return process

            bridge = None
            try:
                # Both setup and start are usable without an interactive terminal.
                run('init')
                run('start', 'Fix the authentication timeout')
                self.assertIn('Fix the authentication timeout', run('status').stdout)
                self.assertIn('"service": "running"', run('doctor').stdout)

                # A CLI report needs no copied task id; the service captures real Git state.
                (root / 'auth.py').write_text('TIMEOUT = 30\n', encoding='utf-8')
                report = root / 'progress.json'
                report.write_text(json.dumps({'agent': 'agent-a', 'summary': 'Timeout adjusted',
                                              'blockers': ['Run authentication tests'],
                                              'changed_files': ['auth.py']}), encoding='utf-8')
                saved = json.loads(run('report', '--file', str(report)).stdout)
                self.assertIn('missing_evidence', [f['code'] for f in saved['review']['flags']])
                run('review', saved['id'], '--decision', 'needs_changes', '--reviewer', 'tester', '--reason', 'Add test evidence')
                self.assertEqual(json.loads(run('review', saved['id']).stdout)['review_status'], 'needs_changes')
                (root / 'spec.md').write_text('Expiry rule must be documented', encoding='utf-8')
                run('ingest', 'spec.md')
                self.assertIn('Expiry rule', run('search', 'Expiry rule').stdout)
                self.assertIn('spec.md', run('graph').stdout)
                self.assertIn('Timeout adjusted', run('search', 'Timeout').stdout)
                self.assertIn('Timeout adjusted', run('timeline').stdout)
                exported = root / 'relay-export.json'
                run('export', '--format', 'json', '--output', str(exported))
                self.assertIn('Timeout adjusted', exported.read_text(encoding='utf-8'))
                self.assertNotEqual(run('export', '--output', str(exported), success=False).returncode, 0)
                handoff = root / 'handoff.md'
                run('handoff', '--output', str(handoff))
                contents = handoff.read_text(encoding='utf-8')
                self.assertIn('Timeout adjusted', contents)
                self.assertIn('Run authentication tests', contents)
                self.assertIn('auth.py', contents)
                self.assertNotIn('.relay/token', contents)

                # A second independent MCP client discovers and reads the task.
                env['RELAY_TOKEN_FILE'] = str(root / '.relay' / 'token')
                env['RELAY_URL'] = f'http://127.0.0.1:{port}'
                bridge = subprocess.Popen([sys.executable, '-m', 'relay.mcp_server'], env=env,
                                          stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                          stderr=subprocess.PIPE, text=True)

                def rpc(number, method, params):
                    bridge.stdin.write(json.dumps({'jsonrpc': '2.0', 'id': number,
                                                   'method': method, 'params': params}) + '\n')
                    bridge.stdin.flush()
                    return json.loads(bridge.stdout.readline())

                self.assertIn('result', rpc(1, 'initialize', {'protocolVersion': '2025-03-26'}))
                result = rpc(2, 'tools/call', {'name': 'list_tasks', 'arguments': {}})['result']
                self.assertFalse(result.get('isError'), result)
                tasks = json.loads(result['content'][0]['text'])
                task_id = next(t['id'] for t in tasks if t['objective'] == 'Fix the authentication timeout')
                result = rpc(3, 'tools/call', {'name': 'get_task_context',
                                               'arguments': {'task_id': task_id}})['result']
                self.assertFalse(result.get('isError'), result)
                self.assertIn('Timeout adjusted', result['content'][0]['text'])
                result = rpc(4, 'tools/call', {'name': 'report_progress', 'arguments': {
                    'task_id': task_id, 'agent': 'agent-b', 'summary': 'Tested the timeout fix'}})['result']
                self.assertFalse(result.get('isError'), result)
                self.assertIn('Tested the timeout fix', run('context').stdout)

                # No manual server management should be needed after a stop.
                run('down')
                time.sleep(.4)
                recovered = rpc(5, 'tools/call', {'name': 'list_tasks', 'arguments': {}})['result']
                self.assertFalse(recovered.get('isError'), recovered)
                self.assertIn('Fix the authentication timeout', recovered['content'][0]['text'])
                self.assertIn('Tested the timeout fix', run('context').stdout)
            finally:
                if bridge is not None:
                    if bridge.stdin:
                        bridge.stdin.close()
                    bridge.wait(timeout=5)
                    if bridge.stdout:
                        bridge.stdout.close()
                    if bridge.stderr:
                        bridge.stderr.close()
                run('down', success=False)
                time.sleep(.3)

    def test_start_initializes_fresh_repo_without_init(self):
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(['git', 'init', '-q', tmp], check=True)
            port = unused_port()
            env = dict(os.environ, PYTHONPATH=SOURCE_ROOT + os.pathsep + os.environ.get('PYTHONPATH', ''))
            base = [sys.executable, '-m', 'relay', '--repo', tmp, '--port', str(port)]
            try:
                result = subprocess.run(base + ['start', 'Fresh task'], input='', text=True,
                                        capture_output=True, env=env, timeout=30)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertTrue((Path(tmp) / '.relay' / 'token').exists())
            finally:
                subprocess.run(base + ['down'], input='', text=True, capture_output=True,
                               env=env, timeout=10)
                time.sleep(.3)


if __name__ == '__main__':
    unittest.main()
