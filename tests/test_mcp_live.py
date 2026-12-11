"""Exercise the actual stdio bridge against a real local Relate service."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from urllib.error import URLError
from urllib.request import Request, urlopen


class LiveMCPTest(unittest.TestCase):
    def test_stdio_bridge_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            subprocess.run(['git', 'init', '-q', str(root)], check=True)
            with socket.socket() as sock:
                sock.bind(('127.0.0.1', 0))
                port = sock.getsockname()[1]
            service = subprocess.Popen([sys.executable, '-m', 'relay', '--repo', str(root), '--port', str(port), 'serve'], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            bridge = None
            try:
                token = root / '.relay' / 'token'
                ready = False
                for _ in range(100):
                    if service.poll() is not None:
                        self.fail(service.stderr.read().decode(errors='replace'))
                    if token.exists():
                        try:
                            req = Request(f'http://127.0.0.1:{port}/health', headers={'Authorization': 'Bearer ' + token.read_text().strip()})
                            with urlopen(req, timeout=1):
                                ready = True
                                break
                        except (OSError, URLError):
                            pass
                    time.sleep(.05)
                self.assertTrue(ready, 'service failed to start')
                req = Request(f'http://127.0.0.1:{port}/task', data=b'{"objective":"MCP integration"}', headers={'Authorization': 'Bearer ' + token.read_text().strip(), 'Content-Type': 'application/json'})
                with urlopen(req, timeout=5) as response:
                    task_id = json.load(response)['id']
                from relay.onboarding import configure_agent
                configured = configure_agent('codex', str(root), port)
                dedicated = root / '.relay' / 'identities' / (configured['identity_id'] + '.token')
                env = dict(os.environ, RELAY_TOKEN_FILE=str(dedicated), RELAY_URL=f'http://127.0.0.1:{port}', RELAY_AGENT='codex')
                bridge = subprocess.Popen([sys.executable, '-m', 'relay.mcp_server'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
                def rpc(number, method, params):
                    bridge.stdin.write(json.dumps({'jsonrpc':'2.0', 'id':number, 'method':method, 'params':params})+'\n')
                    bridge.stdin.flush()
                    return json.loads(bridge.stdout.readline())
                self.assertIn('result', rpc(1, 'initialize', {'protocolVersion':'2025-03-26'}))
                direction = rpc(11, 'tools/call', {'name':'set_direction', 'arguments':{'task_id':task_id, 'vision':'Deliver a reliable fix', 'plan':['Reproduce failure', 'Verify fix']}})
                self.assertFalse(direction['result']['isError'], direction)
                req = Request(f'http://127.0.0.1:{port}/status', headers={'Authorization': 'Bearer ' + token.read_text().strip()})
                with urlopen(req, timeout=5) as response:
                    self.assertEqual(json.load(response)['connections_seen']['codex']['event'], 'MCP initialized')
                report = rpc(2, 'tools/call', {'name':'report_progress', 'arguments':{'task_id':task_id, 'summary':'Bridge report', 'agent':'agent-a', 'knowledge':{'entities':[{'ref':'r','type':'rule','name':'Use secure tokens'}], 'relations':[{'subject':'task','predicate':'GOVERNED_BY','object':'r'}]}}})
                self.assertFalse(report['result']['isError'], report)
                report_data = json.loads(report['result']['content'][0]['text'])
                self.assertEqual(report_data['identity_id'], configured['identity_id'])
                self.assertEqual(report_data['agent'], 'codex')
                related = rpc(21, 'tools/call', {'name':'get_related_context', 'arguments':{'task_id':task_id}})
                self.assertFalse(related['result']['isError'], related)
                result = json.loads(related['result']['content'][0]['text'])
                assertion = result['matches'][0]['path'][0]['assertion']
                self.assertEqual(assertion['object']['name'], 'Use secure tokens')
                graph = rpc(23, 'tools/call', {'name':'get_graph', 'arguments':{'task_id':task_id}})
                self.assertFalse(graph['result']['isError'], graph)
                self.assertEqual(json.loads(graph['result']['content'][0]['text'])['edges'][0]['source_report_id'], assertion['source_report_id'])
                source = rpc(22, 'tools/call', {'name':'get_source_report', 'arguments':{'report_id':assertion['source_report_id']}})
                self.assertIn('Bridge report', source['result']['content'][0]['text'])
                searched = rpc(20, 'tools/call', {'name':'search_context', 'arguments':{'query':'Bridge', 'task_id':task_id}})
                self.assertFalse(searched['result']['isError'], searched)
                self.assertIn('Bridge report', searched['result']['content'][0]['text'])
                review = rpc(24, 'tools/call', {'name':'record_review', 'arguments':{'report_id':assertion['source_report_id'], 'reviewer':'test agent', 'decision':'rejected', 'reason':'Missing proof'}})
                self.assertFalse(review['result']['isError'], review)
                searched = rpc(25, 'tools/call', {'name':'search_context', 'arguments':{'query':'Bridge', 'task_id':task_id}})
                self.assertEqual(json.loads(searched['result']['content'][0]['text'])['matches'][0]['record']['relay_review']['status'], 'rejected')
                tracked = rpc(26, 'tools/call', {'name':'track_information', 'arguments':{'type':'assertion', 'id':assertion['id']}})
                self.assertEqual(json.loads(tracked['result']['content'][0]['text'])['relay_review']['status'], 'rejected')
                context = rpc(3, 'tools/call', {'name':'get_task_context', 'arguments':{'task_id':task_id}})
                self.assertFalse(context['result']['isError'], context)
                self.assertIn('Bridge report', context['result']['content'][0]['text'])
                self.assertIn('Deliver a reliable fix', context['result']['content'][0]['text'])
                event = json.dumps({'hook_event_name':'afterAgentResponse', 'text':'Cursor follow-up', 'conversation_id':'c1', 'generation_id':'g1'})
                hook_cmd = [sys.executable, '-m', 'relay.cursor_hook', '--task', task_id, '--token-file', str(token), '--url', f'http://127.0.0.1:{port}']
                for _ in range(2):
                    hook = subprocess.run(hook_cmd, input=event, text=True, capture_output=True, timeout=10)
                    self.assertEqual(hook.returncode, 0, hook.stderr)
                    self.assertEqual(hook.stdout.strip(), '{}')
                    self.assertFalse(hook.stderr, hook.stderr)
                context = rpc(4, 'tools/call', {'name':'get_task_context', 'arguments':{'task_id':task_id}})
                data = json.loads(context['result']['content'][0]['text'])
                self.assertEqual(sum(x.get('summary') == 'Cursor follow-up' for x in data['reports']), 1)
            finally:
                if bridge:
                    bridge.stdin.close()
                    bridge.wait(timeout=5)
                    bridge.stdout.close()
                    bridge.stderr.close()
                service.terminate()
                service.communicate(timeout=10)
