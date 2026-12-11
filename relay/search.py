"""Deterministic task-scoped retrieval over graph-connected records."""
import json


def search_context(storage, query='', task_id=None, file_path='', limit=20, excluded=None, review_status=None, agent=None, record_type=None, since=None):
    if not isinstance(query, str) or not isinstance(file_path, str):
        raise ValueError('query and file_path must be strings')
    query, file_path = query.strip().casefold(), file_path.strip().replace('\\', '/').casefold()
    if not query and not file_path:
        raise ValueError('Provide a query or file path')
    if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 50:
        raise ValueError('limit must be between 1 and 50')
    if record_type not in (None, '', 'report', 'direction', 'observation'):
        raise ValueError('record_type must be report, direction or observation')
    if task_id:
        task = storage.get_task(task_id)
        if task is None:
            raise ValueError('Task not found')
        tasks = [task]
    else:
        tasks = storage.list_tasks()
    matches = []
    for task in tasks:
        context = storage.task_context(task['id'])
        for report in context['reports']:
            if record_type and record_type != 'report': continue
            if since and report.get('created_at', '')[:10] < since: continue
            if report['id'] in (excluded or set()):
                continue
            if review_status and report.get('relay_review', {}).get('status') != review_status:
                continue
            if agent and report.get('agent', '').casefold() != agent.casefold():
                continue
            paths = [str(x).replace('\\', '/').casefold() for x in report.get('changed_files', [])] + [d.get('path', '').replace('\\', '/').casefold() for d in report.get('documents', [])]
            # File filtering requires explicit report association. We do not infer
            # that every report concerns every changed file in the workspace.
            if file_path and not any(p == file_path for p in paths):
                continue
            searchable = json.dumps([report.get(k) for k in ('summary', 'decisions', 'blockers', 'next_steps', 'changed_files', 'outcomes', 'evidence', 'uncertainties', 'documents')], ensure_ascii=False).casefold()
            if query and query not in searchable:
                continue
            matches.append({'task_id': task['id'], 'task_objective': task.get('objective'), 'source': 'agent_report', 'report': report, 'record': report})
        if not file_path and not review_status and not agent and record_type in (None, '', 'direction'):
            for direction in context['directions']:
                if since and direction.get('created_at', '')[:10] < since: continue
                values = [direction.get(k) for k in ('vision', 'plan', 'constraints', 'success_criteria')]
                if query in json.dumps(values, ensure_ascii=False).casefold():
                    matches.append({'task_id': task['id'], 'task_objective': task.get('objective'), 'source': 'direction', 'record': direction})
        elif file_path and not query and not review_status and not agent and record_type in (None, '', 'observation'):
            for observation in context['observations']:
                if since and observation.get('created_at', '')[:10] < since: continue
                for change in observation.get('snapshot', {}).get('changes', []):
                    if change.get('path', '').replace('\\', '/').casefold() == file_path:
                        matches.append({'task_id':task['id'], 'task_objective':task.get('objective'), 'source':'git_observation', 'record':observation})
                        break
    matches.sort(key=lambda x: (x['record'].get('created_at', ''), x['record'].get('id', '')), reverse=True)
    return {'matches': matches[:limit], 'total_matches': len(matches), 'truncated': len(matches) > limit,
            'scope': {'task_id': task_id, 'query': query, 'file_path': file_path},
            'note': 'Text matching only; absence of a result does not prove the information does not exist. Reports are unverified; Git observations do not prove authorship.'}
