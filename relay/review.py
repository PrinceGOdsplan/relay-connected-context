"""Inspect report storage and flag limited, observable quality concerns."""
import json
import hashlib
from pathlib import Path


def review_summaries(store, task_id=None):
    query = ('MATCH (t:Task {id:$id})-[:HAS_REVIEW]->(v:Review) RETURN v.payload AS payload'
             if task_id else 'MATCH (v:Review) RETURN v.payload AS payload')
    records = [json.loads(row['payload']) for row in store.db.execute(query, {'id':task_id} if task_id else {})]
    records.sort(key=lambda item: (item.get('created_at', ''), item['id']))
    result = {}
    for item in records:
        result[item['report_id']] = {'status':item['decision'], 'reviewer':item['reviewer'],
                                     'reason':item['reason'], 'created_at':item.get('created_at'), 'review_id':item['id'],
                                     'identity_id':item.get('identity_id')}
    return result


def report_summary(summaries, report_id):
    return summaries.get(report_id, {'status':'unreviewed'})


def enrich_handoff(store, handoff, summaries=None):
    summaries = summaries if summaries is not None else review_summaries(store)
    ids = set(handoff.get('report_ids', []))
    for row in store.db.execute('MATCH (h:Handoff {id:$id})-[:HAS_RECOVERY]->(v:Recovery)-[:CONFIRMS_SOURCE]->(r:Report) RETURN r.id AS id', {'id':handoff['id']}):
        ids.add(row['id'])
    for assertion_id in handoff.get('related_assertion_ids', []):
        assertion = store._find('Assertion', assertion_id)
        if assertion:
            ids.add(assertion['source_report_id'])
    result = dict(handoff)
    result['current_reviews'] = {rid:report_summary(summaries, rid) for rid in sorted(ids)}
    lines = ['- Report ' + rid + ': ' + json.dumps(status, ensure_ascii=False)
             for rid, status in result['current_reviews'].items()]
    result['markdown'] = result.get('markdown', '') + '\n\n## Current review decisions\n\n' + (
        '\n'.join(lines) if lines else 'No explicit report references are available for this handoff; inspect its sources.')
    return result


def inspect_report(store, report_id):
    if not isinstance(report_id, str) or not report_id.strip():
        raise ValueError('report_id is required')
    report = store._find('Report', report_id)
    if report is None:
        raise ValueError('Report not found')
    assertions = [json.loads(row['payload']) for row in store.db.execute(
        'MATCH (r:Report {id:$id})-[:ASSERTS]->(a:Assertion) RETURN a.payload AS payload', {'id': report_id})]
    assertions.sort(key=lambda item: item['id'])
    reviews = [json.loads(row['payload']) for row in store.db.execute(
        'MATCH (v:Review)-[:REVIEWS]->(r:Report {id:$id}) RETURN v.payload AS payload', {'id': report_id})]
    reviews.sort(key=lambda item: (item.get('created_at', ''), item['id']))
    fields = []
    for key in sorted(report):
        value = report[key]
        if key == 'documents' and isinstance(value, list):
            for index, doc in enumerate(value):
                fields.append({'field':f'documents[{index}]', 'path':doc.get('path'), 'sha256':doc.get('sha256'),
                               'storage':'Report.payload (full submitted text)', 'searchable':True})
        else:
            fields.append({'field':key, 'storage':'Report.payload',
                           'searchable':key in ('summary','decisions','blockers','next_steps','changed_files','outcomes','evidence','uncertainties')})
    flags = []
    if not report.get('agent'):
        flags.append({'code':'missing_agent', 'message':'The report does not identify its agent or author.'})
    if not report.get('evidence'):
        flags.append({'code':'missing_evidence', 'message':'No supporting evidence was supplied.'})
    if report.get('documents'):
        flags.append({'code':'stored_document_text', 'message':'Full document text is stored and may be returned to connected agents or exported.'})
    if any(a.get('predicate') == 'CONTRADICTS' for a in assertions):
        flags.append({'code':'reported_contradiction', 'message':'An explicit contradiction was reported; inspect its source.'})
    if any(a.get('predicate') == 'CONTRADICTS' and 'rule' in (a['subject'].get('type'), a['object'].get('type')) for a in assertions):
        flags.append({'code':'reported_rule_conflict', 'message':'The report explicitly says a rule is contradicted; inspect the linked claim.'})
    summary = report.get('summary', '').strip().casefold()
    if summary:
        rows = store.db.execute('MATCH (t:Task {id:$id})-[:HAS_REPORT]->(r:Report) RETURN r.payload AS payload', {'id':report['task_id']})
        for row in rows:
            other = json.loads(row['payload'])
            if other['id'] != report_id and other.get('summary', '').strip().casefold() == summary:
                flags.append({'code':'duplicate_summary', 'message':'Another report in this task has the same summary.', 'source_report_id':other['id']})
                break
    project = store.get_task(report['task_id']).get('project')
    if project:
        root = Path(project).resolve()
        for document in report.get('documents', []):
            try:
                path = (root / document.get('path', '')).resolve()
                if path.is_relative_to(root):
                    if not path.is_file():
                        flags.append({'code':'source_file_missing', 'message':'A submitted document path is no longer a file.', 'path':document.get('path')})
                    elif path.stat().st_size <= 256 * 1024:
                        if hashlib.sha256(path.read_bytes()).hexdigest() != document.get('sha256'):
                            flags.append({'code':'source_file_changed', 'message':'Current file content differs from the submitted document.', 'path':document.get('path')})
            except OSError:
                flags.append({'code':'source_file_unreadable', 'message':'Could not check the current document.', 'path':document.get('path')})
    return {'report_id':report_id, 'task_id':report['task_id'], 'source_agent':report.get('agent'),
            'storage':{'engine':'Relate', 'source':'Report.payload', 'links':'Task-HAS_REPORT-Report; Report-ASSERTS-Assertion; Assertion-SUBJECT/OBJECT-entity'},
            'fields':fields, 'assertions':assertions, 'flags':flags, 'reviews':reviews,
            'review_status':reviews[-1]['decision'] if reviews else 'unreviewed',
            'notice':'Review decisions are opinions, not verification. Flags are limited heuristics, not a truth, security, or completeness check. No content was altered.'}
