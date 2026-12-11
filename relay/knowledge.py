"""Provenance-preserving knowledge graph ingestion and bounded traversal.

No model inference: relationships are explicit claims in a source report.
"""
import hashlib
import json
import re

KINDS = {'decision', 'rule', 'file', 'topic', 'requirement', 'issue', 'test', 'service', 'artifact'}
PREDICATES = {'DEPENDS_ON', 'GOVERNED_BY', 'HAS_DECISION', 'INVOLVES', 'RELATES_TO', 'SUPPORTS', 'CONTRADICTS', 'BLOCKED_BY', 'IMPLEMENTS', 'VERIFIES', 'PRODUCES', 'SUPERSEDES'}


def _encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def _normal(value):
    return re.sub(r'\s+', ' ', value.strip()).casefold()


def _key(kind, name):
    if kind == 'file':
        # Preserve case: paths can be case-sensitive on Linux.
        normalized = name.strip().replace('\\', '/')
    else:
        normalized = _normal(name)
    return 'entity:' + hashlib.sha256((kind + '\0' + normalized).encode('utf-8')).hexdigest()


def find_entities(store, query, kind=None, limit=20):
    if not isinstance(query, str) or not query.strip() or len(query) > 2000:
        raise ValueError('query must be a nonempty string of at most 2000 characters')
    if kind is not None and kind not in KINDS:
        raise ValueError('unknown entity type')
    if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 50:
        raise ValueError('limit must be 1 to 50')
    q = _normal(query.replace('\\', '/'))
    matches = []
    for row in store.db.execute('MATCH (e:KnowledgeEntity) RETURN e.id AS id, e.kind AS kind, e.name AS name'):
        name = row['name']
        if (not kind or row['kind'] == kind) and q in _normal(name.replace('\\', '/')):
            exact = (name.strip().replace('\\', '/') == query.strip().replace('\\', '/')) if row['kind'] == 'file' else (_normal(name) == q)
            matches.append({'id':row['id'], 'type':row['kind'], 'name':name,
                            'match':'exact' if exact else 'candidate'})
    matches.sort(key=lambda e:(e['match'] != 'exact', e['name'].casefold(), e['id']))
    return {'matches':matches[:limit], 'total_matches':len(matches), 'truncated':len(matches)>limit,
            'note':'Candidates are suggestions, not automatic merges. File matching preserves case during ingestion.'}


def ingest_report(store, report):
    """Run inside the caller's report transaction; reject bad claims atomically."""
    knowledge = report.get('knowledge', {})
    if not isinstance(knowledge, dict):
        raise ValueError('knowledge must be an object')
    entities = knowledge.get('entities', [])
    relations = knowledge.get('relations', [])
    if not isinstance(entities, list) or not isinstance(relations, list) or len(entities) > 100 or len(relations) > 200:
        raise ValueError('knowledge entities and relations must be bounded lists')
    refs = {'task': {'id':report['task_id'], 'type':'task', 'name':store.get_task(report['task_id']).get('objective', '')}}
    for ent in entities:
        if not isinstance(ent, dict):
            raise ValueError('entity must be an object')
        ref, kind = ent.get('ref'), ent.get('type')
        if not isinstance(ref, str) or not ref.strip() or len(ref) > 120 or ref in refs:
            raise ValueError('entity ref must be unique and nonempty')
        if kind == 'task':
            task_id = ent.get('id')
            task = store.get_task(task_id) if isinstance(task_id, str) else None
            if task is None:
                raise ValueError('task entity must reference an existing task id')
            refs[ref] = {'id':task_id, 'type':'task', 'name':task.get('objective', '')}
        elif kind in KINDS:
            if 'id' in ent:
                if not isinstance(ent['id'], str):
                    raise ValueError('entity id must be a string')
                rows = list(store.db.execute('MATCH (e:KnowledgeEntity {id:$id}) RETURN e.kind AS kind, e.name AS name', {'id':ent['id']}))
                if not rows or rows[0]['kind'] != kind:
                    raise ValueError('entity id must reference an existing entity of the specified type')
                refs[ref] = {'id':ent['id'], 'type':kind, 'name':rows[0]['name']}
                continue
            name = ent.get('name')
            if not isinstance(name, str) or not name.strip() or len(name) > 2000:
                raise ValueError('entity name must be nonempty and at most 2000 characters')
            entity_id = _key(kind, name)
            store.db.execute('MERGE (e:KnowledgeEntity {id: $id}) ON CREATE SET e.kind = $kind, e.name = $name',
                             {'id':entity_id, 'kind':kind, 'name':name.strip()})
            refs[ref] = {'id':entity_id, 'type':kind, 'name':name.strip()}
        else:
            raise ValueError('unsupported entity type')
    # Existing structured reports automatically contribute factual, sourced
    # decision/file claims. Exact keys reuse the same entity across reports.
    generated = []
    for field, kind, predicate in [('decisions','decision','HAS_DECISION'), ('changed_files','file','INVOLVES')]:
        for index, name in enumerate(report.get(field, [])):
            if not isinstance(name, str) or not name.strip() or len(name) > 2000:
                raise ValueError(f'{field} entries must be nonempty strings')
            ref = f'__relay_{field}_{index}'
            if ref in refs:
                raise ValueError('reserved entity ref')
            eid = _key(kind, name)
            store.db.execute('MERGE (e:KnowledgeEntity {id: $id}) ON CREATE SET e.kind = $kind, e.name = $name',
                             {'id':eid, 'kind':kind, 'name':name.strip()})
            refs[ref] = {'id':eid, 'type':kind, 'name':name.strip()}
            generated.append({'subject':'task', 'predicate':predicate, 'object':ref, '_source_field':f'{field}[{index}]'})
    for index, doc in enumerate(report.get('documents', [])):
        if not isinstance(doc, dict) or not isinstance(doc.get('path'), str) or not doc['path']:
            raise ValueError('documents must have project-relative paths')
        name = doc['path']
        ref = f'__relay_document_{index}'
        if ref in refs:
            raise ValueError('reserved entity ref')
        eid = _key('file', name)
        store.db.execute('MERGE (e:KnowledgeEntity {id: $id}) ON CREATE SET e.kind = $kind, e.name = $name',
                         {'id':eid, 'kind':'file', 'name':name})
        refs[ref] = {'id':eid, 'type':'file', 'name':name}
        generated.append({'subject':'task', 'predicate':'INVOLVES', 'object':ref, '_source_field':f'documents[{index}]'})
    for index, relation in enumerate(relations + generated):
        if not isinstance(relation, dict):
            raise ValueError('relation must be an object')
        subject, obj, predicate = relation.get('subject'), relation.get('object'), relation.get('predicate')
        if not isinstance(subject, str) or not isinstance(obj, str) or subject not in refs or obj not in refs or predicate not in PREDICATES:
            raise ValueError('relation requires known refs and a supported predicate')
        left, right = refs[subject], refs[obj]
        if predicate == 'DEPENDS_ON' and (left['type'] != 'task' or right['type'] != 'task' or left['id'] == right['id']):
            raise ValueError('DEPENDS_ON requires two different existing tasks')
        assertion = {'id':f"assertion:{report['id']}:{index}", 'predicate':predicate,
                     'subject':left, 'object':right, 'source_report_id':report['id'],
                     'source_task_id':report['task_id'], 'source_agent':report.get('agent', 'unknown'),
                     'source_identity_id':report.get('identity_id'),
                     'source_field':f'knowledge.relations[{index}]' if index < len(relations) else relation['_source_field'],
                     'timestamp':report.get('created_at', ''), 'status':'reported'}
        subject_label = 'Task' if left['type'] == 'task' else 'KnowledgeEntity'
        object_label = 'Task' if right['type'] == 'task' else 'KnowledgeEntity'
        store.db.execute(f'MATCH (r:Report {{id:$report_id}}), (s:{subject_label} {{id:$subject}}), (o:{object_label} {{id:$object}}) CREATE (r)-[:ASSERTS]->(a:Assertion {{id:$id, payload:$payload}})-[:SUBJECT]->(s) CREATE (a)-[:OBJECT]->(o)',
                         {'report_id':report['id'], 'subject':left['id'], 'object':right['id'], 'id':assertion['id'], 'payload':_encode(assertion)})


def related_context(store, task_id, depth=2, limit=50):
    if not isinstance(task_id, str) or store.get_task(task_id) is None:
        raise ValueError('Task not found')
    if not isinstance(depth, int) or isinstance(depth, bool) or not 1 <= depth <= 3:
        raise ValueError('depth must be 1, 2 or 3')
    if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 100:
        raise ValueError('limit must be between 1 and 100')
    frontier = [(task_id, 'Task', [])]
    visited = {task_id}
    results = []
    seen_assertions = set()
    truncated = False
    for _ in range(depth):
        next_frontier = []
        for node_id, label, path in frontier:
            # These queries traverse persisted graph relationships, not JSON scans.
            for direction, query in [('outgoing', f'MATCH (s:{label} {{id:$id}})<-[:SUBJECT]-(a:Assertion)-[:OBJECT]->(o) RETURN a.payload AS payload'),
                                     ('incoming', f'MATCH (o:{label} {{id:$id}})<-[:OBJECT]-(a:Assertion)-[:SUBJECT]->(s) RETURN a.payload AS payload')]:
                claims = [json.loads(row['payload']) for row in store.db.execute(query, {'id':node_id})]
                claims.sort(key=lambda claim: (claim.get('timestamp', ''), claim['id']))
                for claim in claims:
                    if claim['id'] in seen_assertions:
                        continue
                    seen_assertions.add(claim['id'])
                    target = claim['object'] if direction == 'outgoing' else claim['subject']
                    link = {'direction':direction, 'assertion':claim}
                    new_path = path + [link]
                    if len(results) >= limit:
                        truncated = True
                        break
                    results.append({'entity':target, 'path':new_path})
                    if target['id'] not in visited:
                        visited.add(target['id'])
                        next_frontier.append((target['id'], 'Task' if target['type'] == 'task' else 'KnowledgeEntity', new_path))
                if truncated: break
            if truncated: break
        frontier = next_frontier
        if truncated or not frontier: break
    from .review import review_summaries, report_summary
    summaries = review_summaries(store)
    for match in results:
        for hop in match['path']:
            claim = hop['assertion']
            claim['relay_review'] = report_summary(summaries, claim['source_report_id'])
    return {'task':store.get_task(task_id), 'matches':results, 'depth':depth, 'truncated':truncated,
            'note':'Relationships are explicit agent-reported claims, not independently verified facts; inspect source reports.'}


def graph_view(store, task_id, depth=2, limit=50):
    """Create a bounded node-and-edge view using persisted Relate traversals."""
    result = related_context(store, task_id, depth, limit)
    task = result['task']
    nodes = {task_id:{'id':task_id, 'type':'task', 'name':task.get('objective', task_id)}}
    edges = {}
    for match in result['matches']:
        for hop in match['path']:
            claim = hop['assertion']
            for key in ('subject', 'object'):
                entity = claim[key]
                nodes[entity['id']] = {'id':entity['id'], 'type':entity['type'], 'name':entity.get('name') or entity['id']}
            edges[claim['id']] = {'id':claim['id'], 'source':claim['subject']['id'], 'target':claim['object']['id'],
                                  'predicate':claim['predicate'], 'source_report_id':claim['source_report_id'],
                                  'source_agent':claim['source_agent'], 'status':claim['status'], 'relay_review':claim['relay_review']}
    return {'task_id':task_id, 'nodes':list(nodes.values()), 'edges':list(edges.values()),
            'truncated':result['truncated'], 'note':result['note']}
