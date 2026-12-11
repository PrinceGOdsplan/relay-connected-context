"""Create an isolated, clearly labeled Relay demo project; never deletes data."""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def main():
    relay = shutil.which('relay')
    git = shutil.which('git')
    if not relay or not git:
        raise SystemExit('Install Relay and Git and make sure both commands are on PATH.')
    project = Path(tempfile.mkdtemp(prefix='relay-demo-fixture-')).resolve()
    print(f'Creating synthetic demo project at {project}', file=sys.stderr, flush=True)

    def run(*args):
        completed = subprocess.run([relay, '--repo', str(project), *args], capture_output=True, text=True, encoding='utf-8', timeout=45)
        if completed.returncode:
            raise RuntimeError(f"Relay command {args[0]} failed: {completed.stderr.strip()}")
        return json.loads(completed.stdout)

    try:
        subprocess.run([git, 'init', '-q', str(project)], check=True, capture_output=True, timeout=20)
        docs = project / 'docs'
        docs.mkdir()
        (docs / 'token-spec.md').write_text('# Synthetic demo specification\n\nReset tokens expire after one hour.\n', encoding='utf-8')
        run('up')
        dependency = run('start', 'Prepare the synthetic email delivery service')
        task = run('start', 'Implement the synthetic password reset flow')
        fixture = {
            'agent':'demo-fixture',
            'summary':'Fixture: password reset depends on email and must follow the token expiry rule.',
            'decisions':['Fixture: retain the existing token format.'],
            'blockers':['Fixture: verify the expiry behavior.'],
            'next_steps':['Fixture: check the expiry test and email integration.'],
            'evidence':['Fixture specification: docs/token-spec.md; test execution not claimed.'],
            'knowledge':{
                'entities':[{'ref':'email','type':'task','id':dependency['id']},
                            {'ref':'expiry','type':'rule','name':'Reset tokens expire after one hour'}],
                'relations':[{'subject':'task','predicate':'DEPENDS_ON','object':'email'},
                             {'subject':'task','predicate':'GOVERNED_BY','object':'expiry'}]
            }
        }
        fixture_path = project / 'fixture-report.json'
        fixture_path.write_text(json.dumps(fixture, indent=2), encoding='utf-8')
        report = run('report', '--file', str(fixture_path), '--task', task['id'])
        run('ingest', 'docs/token-spec.md', '--task', task['id'])
        run('review', report['id'], '--decision', 'needs_changes', '--reviewer', 'demo-fixture',
            '--reason', 'Fixture: test execution has not been demonstrated.')
        graph = run('graph', '--task', task['id'])
        predicates = {edge['predicate'] for edge in graph['edges']}
        if not {'DEPENDS_ON', 'GOVERNED_BY'}.issubset(predicates):
            raise RuntimeError('The expected fixture relationships were not returned by Relay.')
        print(json.dumps({'project':str(project), 'task_id':task['id'], 'dependency_id':dependency['id'],
                          'report_id':report['id'], 'graph_edges':len(graph['edges']),
                          'next_steps':['Change directory to the project and run relay dashboard.',
                                        'Run relay related or relay search "token expiry".',
                                        'Run relay down when finished; this does not delete the project.'],
                          'notice':'All seeded content is synthetic fixture data, not a live agent report.'}, indent=2))
    except Exception as exc:
        print(f'Demo setup failed: {exc}\nThe temporary project was left at {project}', file=sys.stderr)
        raise SystemExit(1) from exc


if __name__ == '__main__':
    main()
