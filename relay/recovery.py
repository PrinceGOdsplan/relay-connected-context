"""Suggest and record human-confirmed source links for old handoffs."""
import re


def candidates(store, handoff_id):
    handoff = store.get_handoff(handoff_id)
    if handoff is None: raise ValueError('Handoff not found')
    context = store.task_context(handoff['task_id'])
    text = handoff.get('markdown', '')
    matches = []
    for report in context['reports']:
        rid = report['id']
        if re.search(r'(?<![\w-])' + re.escape(rid) + r'(?![\w-])', text):
            matches.append({'report_id':rid, 'basis':'Exact ID appears in handoff text', 'confirmed':False})
    return {'handoff_id':handoff_id, 'candidates':matches,
            'note':'Suggestions are unverified; confirmation creates a separate provenance record without rewriting the handoff.'}
