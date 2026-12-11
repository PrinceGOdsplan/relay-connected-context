"""Source-labeled timeline and portable, previewable context exports."""
import json


def collect_context(db, task_id=None, excluded=None):
    tasks = [db.get_task(task_id)] if task_id else db.list_tasks()
    if any(t is None for t in tasks):
        raise ValueError('Task not found')
    from .policy import filter_context
    return [filter_context(db.task_context(t['id']), excluded or set()) for t in tasks]


def timeline(db, task_id=None, limit=100, excluded=None):
    if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 500:
        raise ValueError('limit must be between 1 and 500')
    events = []
    for ctx in collect_context(db, task_id, excluded):
        task = ctx['task']
        events.append({'kind': 'task', 'source': 'developer', 'timestamp': task.get('created_at', ''), 'task_id': task['id'], 'task': task.get('objective', ''), 'data': task})
        for field, kind, source in [('reports','report','reported'), ('observations','observation','git'), ('directions','direction','reported'), ('handoffs','handoff','generated'), ('reviews','review','self-reported reviewer')]:
            for record in ctx[field]:
                events.append({'kind':kind, 'source':source, 'timestamp':record.get('created_at', ''), 'task_id':task['id'], 'task':task.get('objective', ''), 'data':record})
    events.sort(key=lambda x: (x['timestamp'], x['data'].get('id', '')), reverse=True)
    return {'events':events[:limit], 'total':len(events), 'truncated':len(events)>limit,
            'note':'Git observations are workspace snapshots, not proof of authorship. Agent reports are unverified.'}


def export_context(db, task_id=None, format='markdown', excluded=None):
    contexts = collect_context(db, task_id, excluded)
    from .knowledge import related_context
    from .policy import filter_related
    related = {ctx['task']['id']:filter_related(related_context(db, ctx['task']['id']), excluded or set()) for ctx in contexts}
    if format == 'json':
        return json.dumps({'format':'relay-context-v1', 'contexts':contexts, 'related':related}, ensure_ascii=False, indent=2)
    if format != 'markdown':
        raise ValueError('format must be markdown or json')
    from .handoff import build_handoff
    parts = ['# Relay context export', '', 'Agent reports are unverified; review before sharing.', '']
    for ctx in contexts:
        parts.append(build_handoff(ctx['task'], ctx['reports'], ctx['observations'], directions=ctx['directions'], related=related[ctx['task']['id']]))
        parts.append('\n---\n')
    return '\n'.join(parts)
