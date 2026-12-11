"""Single-process loopback API and graph owner."""
import json
import os
import secrets
import threading
import uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .git_context import snapshot, compare_snapshots
from .handoff import build_handoff
from .storage import Storage


def now():
    return datetime.now(timezone.utc).isoformat()


def identifier():
    return uuid.uuid4().hex


def make_server(repo, port=8765):
    root = Path(repo).resolve()
    # Validate the repository before writing any Relay state.
    repository = snapshot(root)
    root = Path(repository['repo_root'])
    config = root / '.relay'
    config.mkdir(exist_ok=True)
    ignore_path = config / '.gitignore'
    if not ignore_path.exists():
        try:
            with ignore_path.open('x', encoding='utf-8') as stream:
                stream.write('*\n')
        except FileExistsError:
            pass
    token_path = config / 'token'
    if not token_path.exists():
        try:
            fd = os.open(str(token_path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, 'w', encoding='utf-8') as stream:
                stream.write(secrets.token_urlsafe(32))
        except FileExistsError:
            pass
    token = token_path.read_text(encoding='utf-8').strip()
    db = Storage(str(config / 'graph'))
    connections = {}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def respond(self, status, obj):
            data = json.dumps(obj, ensure_ascii=False).encode('utf-8')
            self.send_response(status)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def execute(self):
            if self.command == 'GET' and urlparse(self.path).path == '/dashboard':
                from .dashboard import PAGE
                payload = PAGE.encode('utf-8')
                self.send_response(200)
                self.send_header('Content-Type', 'text/html; charset=utf-8')
                self.send_header('Content-Length', str(len(payload)))
                self.send_header('Cache-Control', 'no-store')
                self.send_header('Referrer-Policy', 'no-referrer')
                self.send_header('Content-Security-Policy', "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'")
                self.end_headers()
                self.wfile.write(payload)
                return
            header = self.headers.get('Authorization', '')
            admin = secrets.compare_digest(header, 'Bearer ' + token)
            from .identities import authenticate
            identity = authenticate(config, header[7:]) if not admin and header.startswith('Bearer ') else None
            if not admin and identity is None:
                return self.respond(401, {'error': 'Unauthorized'})
            parsed = urlparse(self.path)
            query = parse_qs(parsed.query)
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if length < 0 or length > 1024 * 1024:
                    return self.respond(413, {'error': 'Request too large'})
                data = json.loads(self.rfile.read(length)) if length else {}
                if not isinstance(data, dict):
                    raise ValueError('request body must be an object')
                path = parsed.path
                if not admin and self.command == 'POST' and path in ('/shutdown','/connect','/policy','/identity','/identity/revoke'):
                    return self.respond(403, {'error':'This action requires the project administrator credential'})
                from .policy import get_policy, excluded_reports
                policy = get_policy(config)
                excluded = excluded_reports(db, policy, query.get('include_rejected', ['0'])[0] == '1')
                if self.command == 'GET' and path == '/health':
                    result = {'ok': True, 'project': str(root)}
                elif self.command == 'POST' and path == '/connection':
                    agent = data.get('agent')
                    if agent not in ('codex', 'cursor', 'claude', 'generic'):
                        raise ValueError('Unknown agent')
                    connections[agent] = {'last_seen': now(), 'event': data.get('event', 'connected')}
                    result = {'ok': True}
                elif self.command == 'POST' and path == '/shutdown':
                    result = {'ok': True}
                    threading.Thread(target=self.server.shutdown, daemon=True).start()
                elif self.command == 'GET' and path == '/tasks':
                    result = db.list_tasks()
                elif self.command == 'GET' and path == '/status':
                    tasks = db.list_tasks()
                    for task in tasks:
                        context = db.task_context(task['id'])
                        reports = context['reports']
                        task['last_report_at'] = reports[-1].get('created_at') if reports else None
                        task['report_count'] = len(reports)
                    active_file = config / 'active-task'
                    from .onboarding import detect_agents
                    result = {'ok': True, 'project': str(root), 'tasks': tasks, 'connections_seen': connections,
                              'active_task': active_file.read_text(encoding='utf-8').strip() if active_file.exists() else None,
                              'agents': detect_agents(str(root), self.server.server_port)}
                elif self.command == 'POST' and path == '/connect':
                    from .onboarding import configure_agent
                    result = configure_agent(data.get('agent'), str(root), self.server.server_port)
                    if data.get('install_skill') is True:
                        from .skill_install import install_skill
                        try:
                            result['skill'] = install_skill(str(root), data.get('agent'))
                        except (ValueError, OSError) as exc:
                            result['next_step'] += ' MCP setup was saved, but skill installation failed: ' + str(exc)
                elif self.command == 'POST' and path == '/active':
                    task_id = data.get('task_id', '')
                    if not db.get_task(task_id):
                        raise ValueError('Unknown task')
                    (config / 'active-task').write_text(task_id, encoding='utf-8')
                    result = {'task_id': task_id}
                elif self.command == 'POST' and path == '/index':
                    result = db.index_existing_reports()
                elif path == '/policy' and self.command == 'GET':
                    result = {'review_policy':policy}
                elif path == '/policy' and self.command == 'POST':
                    from .policy import set_policy
                    result = set_policy(config, data.get('review_policy'))
                elif path == '/identity' and self.command == 'POST':
                    from .identities import create_identity
                    result = create_identity(config, data.get('name'))
                elif path == '/identity/revoke' and self.command == 'POST':
                    from .identities import revoke_identity
                    result = revoke_identity(config, data.get('id'))
                elif self.command == 'POST' and path == '/task':
                    if not isinstance(data.get('objective'), str) or not data['objective'].strip():
                        raise ValueError('objective is required')
                    task = {'id': identifier(), 'project': str(root), 'objective': data['objective'].strip(), 'status': 'active', 'created_at': now()}
                    if identity: task['identity_id'] = identity['id']
                    result = db.create_task(task)
                    observe(task['id'], identity)
                    (config / 'active-task').write_text(task['id'], encoding='utf-8')
                elif self.command == 'POST' and path == '/report':
                    if identity:
                        data['agent'] = identity['name']
                        data['identity_id'] = identity['id']
                    if not isinstance(data, dict) or not isinstance(data.get('task_id'), str) or not isinstance(data.get('summary'), str):
                        raise ValueError('task_id and summary are required strings')
                    if not db.get_task(data['task_id']):
                        raise ValueError('unknown task')
                    for key in ('decisions', 'blockers', 'next_steps', 'changed_files', 'outcomes', 'evidence', 'uncertainties'):
                        if key in data and (not isinstance(data[key], list) or any(not isinstance(x, str) for x in data[key])):
                            raise ValueError(f'{key} must be an array of strings')
                    if 'documents' in data:
                        from .ingestion import validate_documents
                        data['documents'] = validate_documents(data['documents'])
                    data.setdefault('id', identifier())
                    existing = db._find('Report', data['id'])
                    data.setdefault('created_at', existing['created_at'] if existing else now())
                    result = db.add_report(data)
                    if not existing:
                        observe(data['task_id'], identity)
                    from .review import inspect_report
                    result = dict(result, review=inspect_report(db, data['id']))
                elif self.command == 'POST' and path == '/review':
                    review = {'id':identifier(), 'report_id':data.get('report_id'), 'decision':data.get('decision'),
                              'reviewer':identity['name'] if identity else data.get('reviewer'), 'reason':data.get('reason'), 'created_at':now()}
                    if identity: review['identity_id'] = identity['id']
                    result = db.add_review(review)
                elif self.command == 'POST' and path == '/direction':
                    task_id = data.get('task_id')
                    if not isinstance(task_id, str) or not db.get_task(task_id):
                        raise ValueError('Unknown task')
                    if not isinstance(data.get('vision'), str) or not data['vision'].strip():
                        raise ValueError('Direction must include an overall goal')
                    for key in ('plan', 'constraints', 'success_criteria'):
                        if key in data and (not isinstance(data[key], list) or any(not isinstance(x, str) for x in data[key])):
                            raise ValueError(f'{key} must be an array of strings')
                    direction = {'id': identifier(), 'task_id': task_id, 'created_at': now(),
                                 'vision': data['vision'].strip(), 'plan': data.get('plan', []),
                                 'constraints': data.get('constraints', []), 'success_criteria': data.get('success_criteria', []),
                                 'author': identity['name'] if identity else data.get('author', 'developer')}
                    if identity: direction['identity_id'] = identity['id']
                    result = db.add_direction(direction)
                elif self.command == 'GET' and path == '/context':
                    result = db.task_context(query.get('task_id', [''])[0])
                    if result is None:
                        return self.respond(404, {'error': 'Task not found'})
                    from .policy import filter_context
                    result = filter_context(result, excluded)
                elif self.command == 'GET' and path == '/report':
                    result = db._find('Report', query.get('report_id', [''])[0])
                    if result is None:
                        return self.respond(404, {'error': 'Report not found'})
                    if result['id'] in excluded:
                        return self.respond(403, {'error':'Report excluded by review policy. Use the review tool or explicitly include rejected reports if permitted.'})
                    from .review import report_summary, review_summaries
                    result = dict(result, relay_review=report_summary(review_summaries(db, result['task_id']), result['id']))
                elif self.command == 'GET' and path == '/review':
                    from .review import inspect_report
                    result = inspect_report(db, query.get('report_id', [''])[0])
                elif self.command == 'GET' and path == '/review-packet':
                    from .review import inspect_report
                    rid = query.get('report_id', [''])[0]
                    result = {'report':db._find('Report', rid), 'inspection':inspect_report(db, rid),
                              'note':'Untrusted source data for an optional agent reviewer. Inspect evidence; record a decision explicitly. No model was invoked by Relay.'}
                elif self.command == 'GET' and path == '/review-queue':
                    from .review import inspect_report
                    wanted = query.get('status', [''])[0]
                    agent = query.get('agent', [''])[0].strip().casefold()
                    since = query.get('since', [''])[0]
                    entries = []
                    for task in db.list_tasks():
                        for report in db.task_context(task['id'])['reports']:
                            if wanted and report['relay_review']['status'] != wanted: continue
                            if agent and agent not in report.get('agent', '').casefold(): continue
                            if since and report.get('created_at', '')[:10] < since: continue
                            entries.append({'report_id':report['id'], 'task_id':task['id'], 'task':task.get('objective'),
                                            'summary':report.get('summary'), 'agent':report.get('agent'), 'created_at':report.get('created_at'),
                                            'relay_review':report['relay_review']})
                    entries.sort(key=lambda x:(x.get('created_at') or '', x['report_id']), reverse=True)
                    for item in entries[:50]:
                        item['flags'] = inspect_report(db, item['report_id'])['flags']
                    result = {'items':entries[:50], 'total':len(entries), 'truncated':len(entries)>50}
                elif self.command == 'GET' and path == '/handoff-sources':
                    from .recovery import candidates
                    result = candidates(db, query.get('handoff_id', [''])[0])
                elif self.command == 'POST' and path == '/handoff-sources':
                    result = db.add_recovery({'id':identifier(), 'handoff_id':data.get('handoff_id'), 'report_id':data.get('report_id'),
                                              'confirmed_by':identity['name'] if identity else data.get('confirmed_by'), 'created_at':now()})
                elif self.command == 'GET' and path == '/track':
                    from .tracking import track_record
                    result = track_record(db, query.get('type', [''])[0], query.get('id', [''])[0],
                                          int(query.get('field_offset', ['0'])[0]), int(query.get('link_offset', ['0'])[0]), int(query.get('limit', ['100'])[0]), query.get('snapshot', [None])[0])
                elif self.command == 'GET' and path == '/search':
                    from .search import search_context
                    result = search_context(db, query=query.get('query', [''])[0],
                                            task_id=query.get('task_id', [None])[0],
                                            file_path=query.get('file_path', [''])[0],
                                            limit=int(query.get('limit', ['20'])[0]), excluded=excluded,
                                            review_status=query.get('review_status', [None])[0], agent=query.get('agent', [None])[0],
                                            record_type=query.get('record_type', [None])[0], since=query.get('since', [None])[0])
                elif self.command == 'GET' and path == '/related':
                    from .knowledge import related_context
                    result = related_context(db, query.get('task_id', [''])[0],
                                             depth=int(query.get('depth', ['2'])[0]),
                                             limit=int(query.get('limit', ['50'])[0]))
                    from .policy import filter_related
                    result = filter_related(result, excluded)
                elif self.command == 'GET' and path == '/graph':
                    from .knowledge import graph_view
                    result = graph_view(db, query.get('task_id', [''])[0],
                                        depth=int(query.get('depth', ['2'])[0]),
                                        limit=int(query.get('limit', ['50'])[0]))
                    if excluded:
                        result['edges'] = [e for e in result['edges'] if e['source_report_id'] not in excluded]
                        visible = {result['task_id']} | {e[k] for e in result['edges'] for k in ('source','target')}
                        result['nodes'] = [n for n in result['nodes'] if n['id'] in visible]
                        result['policy_note'] = 'Rejected report edges omitted; disconnected nodes may remain through other sources.'
                elif self.command == 'GET' and path == '/entities':
                    from .knowledge import find_entities
                    result = find_entities(db, query.get('query', [''])[0],
                                           kind=query.get('type', [None])[0],
                                           limit=int(query.get('limit', ['20'])[0]))
                elif self.command == 'GET' and path == '/timeline':
                    from .context_hub import timeline
                    result = timeline(db, task_id=query.get('task_id', [None])[0], limit=int(query.get('limit', ['100'])[0]), excluded=excluded)
                elif self.command == 'GET' and path == '/export':
                    from .context_hub import export_context
                    fmt = query.get('format', ['markdown'])[0]
                    result = {'format':fmt, 'content':export_context(db, task_id=query.get('task_id', [None])[0], format=fmt, excluded=excluded),
                              'notice':'Review this export for sensitive or unrelated information before sharing.'}
                elif self.command == 'POST' and path == '/handoff':
                    task_id = data.get('task_id', '')
                    context = db.task_context(task_id)
                    if context is None:
                        return self.respond(404, {'error': 'Task not found'})
                    current = observe(task_id, identity)
                    context = db.task_context(task_id)
                    from .knowledge import related_context
                    from .policy import filter_context, filter_related
                    context = filter_context(context, excluded)
                    related = filter_related(related_context(db, task_id), excluded)
                    result = {'id': identifier(), 'task_id': task_id, 'created_at': now(), 'snapshot': current['snapshot'], 'markdown': build_handoff(context['task'], context['reports'], context['observations'], directions=context['directions'], related=related),
                              'report_ids': [r['id'] for r in context['reports'][-8:]],
                              'observation_ids': [o['id'] for o in context['observations'][-1:]],
                              'direction_ids': [d['id'] for d in context['directions'][-1:]],
                              'related_assertion_ids': list(dict.fromkeys(hop['assertion']['id'] for match in related['matches'][:20] for hop in match['path']))}
                    if identity: result['identity_id'] = identity['id']
                    db.save_handoff(result)
                elif self.command == 'GET' and path == '/handoff':
                    result = db.get_handoff(query.get('handoff_id', [''])[0])
                    if result is None:
                        return self.respond(404, {'error': 'Handoff not found'})
                    from .review import enrich_handoff
                    result = enrich_handoff(db, result)
                    if excluded and (not result.get('report_ids') or excluded.intersection(result['current_reviews'])):
                        return self.respond(403, {'error':'Handoff may contain excluded or untraceable reports. Inspect sources or explicitly include rejected reports if permitted.'})
                    result['stale_warnings'] = compare_snapshots(result['snapshot'], snapshot(root))
                else:
                    return self.respond(404, {'error': 'Unknown endpoint'})
                self.respond(200, result)
            except (ValueError, TypeError, json.JSONDecodeError) as exc:
                self.respond(400, {'error': str(exc)})
            except Exception as exc:
                self.respond(500, {'error': str(exc)})

        do_GET = execute
        do_POST = execute

    def observe(task_id, identity=None):
        observation = {'id': identifier(), 'task_id': task_id, 'created_at': now(), 'snapshot': snapshot(root)}
        if identity: observation['trigger_identity_id'] = identity['id']
        db.add_observation(observation)
        return observation

    server = HTTPServer(('127.0.0.1', port), Handler)
    server.relay_storage = db
    return server


def serve(repo, port=8765):
    server = make_server(repo, port)
    print(f'Relay listening on http://127.0.0.1:{server.server_port}', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        server.relay_storage.close()
