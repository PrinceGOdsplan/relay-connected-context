"""CLI for the local Relay service."""
import argparse
import hashlib
import json
import os
import subprocess
import shutil
import sys
import time
import webbrowser
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, build_opener, ProxyHandler


def project_port(repo):
    path = os.path.normcase(str(Path(repo).resolve()))
    return 20000 + int(hashlib.sha256(path.encode('utf-8')).hexdigest()[:8], 16) % 30000


def active_task(repo, explicit=None):
    if explicit:
        return explicit
    file = Path(repo) / '.relay' / 'active-task'
    if not file.exists() or not file.read_text(encoding='utf-8').strip():
        raise RuntimeError('No active task yet. Run: relay start "Describe your task"')
    return file.read_text(encoding='utf-8').strip()


def call(repo, port, method, endpoint, data=None):
    token_file = Path(repo).resolve() / '.relay' / 'token'
    if not token_file.exists():
        raise RuntimeError('Relay is not initialized. Run: relay serve --repo <project>')
    token = token_file.read_text(encoding='utf-8').strip()
    payload = json.dumps(data).encode() if data is not None else None
    request = Request(f'http://127.0.0.1:{port}{endpoint}', data=payload, method=method,
                      headers={'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json'})
    try:
        with build_opener(ProxyHandler({})).open(request, timeout=20) as response:
            result = json.load(response)
    except HTTPError as exc:
        raise RuntimeError(json.loads(exc.read()).get('error', str(exc))) from exc
    except URLError as exc:
        raise RuntimeError('Relay service is unavailable; run relay serve in another terminal.') from exc
    # Prevent accidentally operating on a different project when the port is reused.
    return result


def ensure_service(repo, port):
    try:
        health = call(repo, port, 'GET', '/health')
        if Path(health['project']).resolve() != Path(repo).resolve():
            raise RuntimeError('Port is serving a different project; choose --port')
        return health
    except RuntimeError as exc:
        if 'unavailable' not in str(exc) and 'not initialized' not in str(exc):
            raise
    cmd = [sys.executable, '-m', 'relay', '--repo', repo, '--port', str(port), 'serve']
    flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0) if os.name == 'nt' else 0
    proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, creationflags=flags,
                            start_new_session=os.name != 'nt')
    for _ in range(100):
        if proc.poll() is not None:
            raise RuntimeError('Relay could not start; run relay serve for details or choose --port')
        try:
            health = call(repo, port, 'GET', '/health')
            if Path(health['project']).resolve() != Path(repo).resolve():
                raise RuntimeError('Port is serving a different project; choose --port')
            return health
        except RuntimeError as exc:
            if 'unavailable' not in str(exc) and 'not initialized' not in str(exc):
                raise
        time.sleep(.1)
    proc.terminate()
    raise RuntimeError('Timed out starting Relay')


def display(result, command):
    if not sys.stdout.isatty():
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return
    if command in ('handoff', 'show'):
        print(result['markdown'])
        print(f"\nHandoff ID: {result['id']}")
    elif command == 'start':
        print(f"Started: {result['objective']}\nThis is now your active task.")
    elif command == 'status':
        print('Relay is running.')
        for task in result['tasks']:
            marker = ' (active)' if task['id'] == result.get('active_task') else ''
            print(f"  {task['objective']}{marker}: {task['report_count']} report(s)")
        if not result['tasks']:
            print('  No tasks yet. Run relay start.')
        for agent in result.get('agents', []):
            seen = result.get('connections_seen', {}).get(agent['agent'])
            state = f"MCP initialized at {seen['last_seen']}" if seen else 'connection not yet observed'
            print(f"  {agent['agent'].title()}: {agent['configuration']}; {state}")
    elif command == 'timeline':
        for event in result['events']:
            print(f"{event['timestamp']}  {event['kind']} ({event['source']}) · {event['task']}")
            content = event['data'].get('summary') or event['data'].get('vision')
            if content:
                print(f'  {content}')
        if not result['events']:
            print('No shared activity yet.')
    elif command == 'export' and 'content' in result:
        print(result['content'])
    elif command == 'connect':
        print(f"{result['agent'].title()} setup saved to {result['path']}.")
        print(result['next_step'])
        print('Saved configuration does not yet confirm a live connection.')
    elif command == 'init':
        print('Relay is ready and running in the background.')
        print(f"Local address: {result['url']}")
        for agent in result['agents']:
            print(f"  {agent['agent'].title()}: {'installed' if agent['installed'] else 'not detected'}; {agent['configuration']}")
        print('Connect an agent: relay connect codex, cursor, claude or generic')
        print('Begin a task: relay start')
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2))


def main():
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if hasattr(sys.stderr, 'reconfigure'):
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    parser = argparse.ArgumentParser(prog='relay')
    parser.add_argument('--repo', default='.', help='Git repository path')
    parser.add_argument('--port', type=int, help='Override project-specific local port')
    sub = parser.add_subparsers(dest='command')
    sub.add_parser('serve')
    sub.add_parser('init')
    sub.add_parser('up')
    sub.add_parser('down')
    sub.add_parser('dashboard')
    sub.add_parser('open')
    task = sub.add_parser('start'); task.add_argument('objective', nargs='?')
    connect = sub.add_parser('connect'); connect.add_argument('agent', nargs='?', choices=('codex', 'cursor', 'claude', 'generic'))
    skill = sub.add_parser('skill'); skill.add_argument('agent', choices=('codex', 'cursor', 'claude'))
    sub.add_parser('status')
    sub.add_parser('doctor')
    sub.add_parser('index')
    policy = sub.add_parser('policy'); policy.add_argument('mode', nargs='?', choices=('warn','exclude','require_explicit'))
    identity = sub.add_parser('identity'); identity.add_argument('name', nargs='?'); identity.add_argument('--revoke', metavar='ID')
    recovery = sub.add_parser('handoff-sources'); recovery.add_argument('handoff_id'); recovery.add_argument('--confirm'); recovery.add_argument('--by')
    report = sub.add_parser('report'); report.add_argument('--file'); report.add_argument('--text'); report.add_argument('--task')
    review = sub.add_parser('review'); review.add_argument('report_id'); review.add_argument('--decision', choices=('approved','rejected','needs_changes')); review.add_argument('--reviewer'); review.add_argument('--reason')
    track = sub.add_parser('track'); track.add_argument('type'); track.add_argument('id'); track.add_argument('--field-offset', type=int, default=0); track.add_argument('--link-offset', type=int, default=0); track.add_argument('--limit', type=int, default=100); track.add_argument('--snapshot')
    ingest = sub.add_parser('ingest'); ingest.add_argument('path'); ingest.add_argument('--task'); ingest.add_argument('--summary')
    context = sub.add_parser('context'); context.add_argument('--task'); context.add_argument('--include-rejected', action='store_true')
    handoff = sub.add_parser('handoff'); handoff.add_argument('--task'); handoff.add_argument('--output'); handoff.add_argument('--include-rejected', action='store_true')
    show = sub.add_parser('show'); show.add_argument('id'); show.add_argument('--include-rejected', action='store_true')
    timeline = sub.add_parser('timeline'); timeline.add_argument('--task'); timeline.add_argument('--limit', type=int, default=100)
    search = sub.add_parser('search'); search.add_argument('query', nargs='?', default=''); search.add_argument('--file', default=''); search.add_argument('--task'); search.add_argument('--limit', type=int, default=20); search.add_argument('--review-status', choices=('unreviewed','approved','rejected','needs_changes')); search.add_argument('--agent'); search.add_argument('--include-rejected', action='store_true')
    related = sub.add_parser('related'); related.add_argument('--task'); related.add_argument('--depth', type=int, default=2); related.add_argument('--limit', type=int, default=50); related.add_argument('--include-rejected', action='store_true')
    graph = sub.add_parser('graph'); graph.add_argument('--task'); graph.add_argument('--depth', type=int, default=2); graph.add_argument('--limit', type=int, default=50); graph.add_argument('--include-rejected', action='store_true')
    entities = sub.add_parser('entities'); entities.add_argument('query'); entities.add_argument('--type', choices=('rule','decision','file','topic','requirement','issue','test','service','artifact')); entities.add_argument('--limit', type=int, default=20)
    export = sub.add_parser('export'); export.add_argument('--task'); export.add_argument('--format', choices=('markdown','json'), default='markdown'); export.add_argument('--output'); export.add_argument('--include-rejected', action='store_true')
    args = parser.parse_args()
    args.command = args.command or 'init'
    try:
        from .git_context import snapshot
        args.repo = snapshot(args.repo)['repo_root']
        args.port = args.port or project_port(args.repo)
        if args.command == 'serve':
            from .service import serve
            serve(args.repo, args.port)
            return
        if args.command == 'down':
            print(json.dumps(call(args.repo, args.port, 'POST', '/shutdown', {}), indent=2))
            return
        health = ensure_service(args.repo, args.port)
        if args.command == 'skill':
            from .skill_install import install_skill
            display(install_skill(args.repo, args.agent), 'skill')
            return
        if args.command in ('dashboard', 'open'):
            token = (Path(args.repo) / '.relay' / 'token').read_text(encoding='utf-8').strip()
            url = f'http://127.0.0.1:{args.port}/dashboard#token={token}'
            if not webbrowser.open(url):
                raise RuntimeError('Could not open a browser; run relay dashboard from your desktop session')
            print('Opened Relay in your browser.')
            return
        if args.command in ('init', 'up'):
            health['url'] = f'http://127.0.0.1:{args.port}'
            if args.command == 'init':
                from .onboarding import detect_agents
                health['agents'] = detect_agents(args.repo, args.port)
                health['next_step'] = 'Run relay connect codex or relay connect cursor, then relay start.'
            display(health, args.command)
            return
        if args.command == 'connect':
            from .onboarding import detect_agents, configure_agent
            agent = args.agent
            if not agent:
                for item in detect_agents(args.repo, args.port):
                    print(f"{item['agent']}: {'installed' if item['installed'] else 'not detected'}; {item['configuration']}")
                if not sys.stdin.isatty():
                    raise RuntimeError('Choose an agent: codex, cursor, claude or generic')
                agent = input('Connect which agent (codex/cursor/claude/generic)? ').strip().lower()
            if agent not in ('codex', 'cursor', 'claude', 'generic'):
                raise ValueError('Choose codex, cursor, claude or generic')
            if agent == 'generic':
                from .onboarding import generic_config
                print(json.dumps(generic_config(args.repo, args.port), ensure_ascii=False, indent=2))
                return
            configured = configure_agent(agent, args.repo, args.port)
            from .skill_install import install_skill
            try:
                configured['skill'] = install_skill(args.repo, agent)
            except (ValueError, OSError) as exc:
                configured['next_step'] += ' MCP setup was saved, but skill installation failed: ' + str(exc)
            display(configured, 'connect')
            return
        if args.command == 'start':
            objective = args.objective
            if not objective and sys.stdin.isatty():
                objective = input('What are you working on? ').strip()
            if not objective:
                raise ValueError('Provide a task, e.g. relay start "Fix login"')
            result = call(args.repo, args.port, 'POST', '/task', {'objective': objective})
            (Path(args.repo) / '.relay' / 'active-task').write_text(result['id'], encoding='utf-8')
        elif args.command == 'index':
            result = call(args.repo, args.port, 'POST', '/index', {})
        elif args.command == 'policy':
            result = call(args.repo, args.port, 'POST' if args.mode else 'GET', '/policy', {'review_policy':args.mode} if args.mode else None)
        elif args.command == 'identity':
            if bool(args.name) == bool(args.revoke):
                raise ValueError('Provide a name to create an identity or --revoke ID')
            result = call(args.repo, args.port, 'POST', '/identity/revoke' if args.revoke else '/identity', {'id':args.revoke} if args.revoke else {'name':args.name})
        elif args.command == 'handoff-sources':
            if args.confirm:
                result = call(args.repo, args.port, 'POST', '/handoff-sources', {'handoff_id':args.handoff_id, 'report_id':args.confirm, 'confirmed_by':args.by})
            else:
                result = call(args.repo, args.port, 'GET', '/handoff-sources?' + urlencode({'handoff_id':args.handoff_id}))
        elif args.command == 'status':
            result = call(args.repo, args.port, 'GET', '/status')
            from .onboarding import detect_agents
            result['agents'] = detect_agents(args.repo, args.port)
            active = Path(args.repo) / '.relay' / 'active-task'
            result['active_task'] = active.read_text(encoding='utf-8').strip() if active.exists() else None
        elif args.command == 'doctor':
            from .onboarding import detect_agents
            state = call(args.repo, args.port, 'GET', '/status')
            result = {'service':'running', 'python':sys.executable, 'git':shutil.which('git'),
                      'agents':detect_agents(args.repo, args.port), 'connections_seen':state.get('connections_seen', {}),
                      'note':'Configuration and a past initialization do not prove an agent is connected now or reporting.'}
        elif args.command == 'ingest':
            from .ingestion import read_project_document
            document = read_project_document(args.repo, args.path)
            data = {'task_id':active_task(args.repo, args.task), 'agent':'developer',
                    'summary':args.summary or ('Ingested document: ' + document['path']), 'documents':[document]}
            result = call(args.repo, args.port, 'POST', '/report', data)
        elif args.command == 'report':
            if bool(args.file) == bool(args.text):
                raise ValueError('Provide either --file REPORT.json or --text "Progress update"')
            data = json.loads(Path(args.file).read_text(encoding='utf-8')) if args.file else {'summary': args.text, 'agent': 'developer'}
            if not isinstance(data, dict):
                raise ValueError('Report must be a JSON object')
            data['task_id'] = active_task(args.repo, args.task)
            result = call(args.repo, args.port, 'POST', '/report', data)
        elif args.command == 'review':
            if args.decision:
                result = call(args.repo, args.port, 'POST', '/review', {'report_id':args.report_id, 'decision':args.decision, 'reviewer':args.reviewer, 'reason':args.reason})
            else:
                result = call(args.repo, args.port, 'GET', '/review?' + urlencode({'report_id':args.report_id}))
        elif args.command == 'track':
            params = {'type':args.type, 'id':args.id, 'field_offset':args.field_offset, 'link_offset':args.link_offset, 'limit':args.limit}
            if args.snapshot: params['snapshot'] = args.snapshot
            result = call(args.repo, args.port, 'GET', '/track?' + urlencode(params))
        elif args.command == 'context':
            result = call(args.repo, args.port, 'GET', '/context?' + urlencode({'task_id': active_task(args.repo, args.task), 'include_rejected':int(args.include_rejected)}))
        elif args.command == 'handoff':
            result = call(args.repo, args.port, 'POST', '/handoff?' + urlencode({'include_rejected':int(args.include_rejected)}), {'task_id': active_task(args.repo, args.task)})
            if args.output:
                Path(args.output).write_text(result['markdown'], encoding='utf-8')
        elif args.command == 'timeline':
            params = {'limit': args.limit}
            if args.task: params['task_id'] = args.task
            result = call(args.repo, args.port, 'GET', '/timeline?' + urlencode(params))
        elif args.command == 'search':
            params = {'query': args.query, 'file_path': args.file, 'limit': args.limit}
            if args.task: params['task_id'] = args.task
            if args.review_status: params['review_status'] = args.review_status
            if args.agent: params['agent'] = args.agent
            if args.include_rejected: params['include_rejected'] = 1
            result = call(args.repo, args.port, 'GET', '/search?' + urlencode(params))
        elif args.command in ('related', 'graph'):
            params = {'task_id':active_task(args.repo, args.task), 'depth':args.depth, 'limit':args.limit}
            if args.include_rejected: params['include_rejected'] = 1
            result = call(args.repo, args.port, 'GET', ('/related?' if args.command == 'related' else '/graph?') + urlencode(params))
        elif args.command == 'entities':
            params = {'query':args.query, 'limit':args.limit}
            if args.type: params['type'] = args.type
            result = call(args.repo, args.port, 'GET', '/entities?' + urlencode(params))
        elif args.command == 'export':
            params = {'format': args.format}
            if args.include_rejected: params['include_rejected'] = 1
            if args.task: params['task_id'] = args.task
            result = call(args.repo, args.port, 'GET', '/export?' + urlencode(params))
            if args.output:
                # Avoid silently replacing a previous export.
                with Path(args.output).open('x', encoding='utf-8', newline='\n') as stream:
                    stream.write(result['content'])
                result = {'saved': str(Path(args.output).resolve()), 'notice': result['notice']}
        else:
            result = call(args.repo, args.port, 'GET', '/handoff?' + urlencode({'handoff_id': args.id, 'include_rejected':int(args.include_rejected)}))
        display(result, args.command)
    except (OSError, RuntimeError, ValueError) as exc:
        print(f'relay: {exc}', file=sys.stderr)
        raise SystemExit(1) from exc


if __name__ == '__main__':
    main()
