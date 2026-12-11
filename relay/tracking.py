"""Locate existing Relay records without rewriting or inferring their contents."""
import json
import hashlib

# These are Relay's persisted node labels. Internal marker and derivative nodes
# are included so that a caller can explain where data was placed.
LABELS = {'task':'Task', 'report':'Report', 'observation':'Observation',
          'handoff':'Handoff', 'direction':'Direction', 'review':'Review',
          'assertion':'Assertion', 'entity':'KnowledgeEntity', 'project':'Project',
          'decision':'Decision', 'blocker':'Blocker', 'file':'File',
          'file_observation':'FileObservation', 'knowledge_index':'KnowledgeIndex', 'recovery':'Recovery'}


def track_record(store, kind, record_id, field_offset=0, link_offset=0, limit=100, snapshot=None):
    if any(not isinstance(x, int) or isinstance(x, bool) or x < 0 for x in (field_offset, link_offset)) or not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 100:
        raise ValueError('Offsets must be nonnegative and limit must be 1 to 100')
    label = LABELS.get(kind)
    if not label or not isinstance(record_id, str) or not record_id.strip():
        raise ValueError('A supported type and nonempty id are required')
    # Only the allowlisted label is interpolated; identifiers are parameters.
    rows = list(store.db.execute(f'MATCH (n:{label} {{id:$id}}) RETURN n AS node LIMIT 1', {'id':record_id}))
    if not rows:
        raise ValueError('Record not found')
    # Different Relate versions expose node properties differently; query the
    # known scalar properties directly instead of relying on node serialization.
    fields = ['id']
    data = store._find(label, record_id) if label not in ('Project','KnowledgeEntity','KnowledgeIndex') else None
    if data is not None:
        def walk(value, path, depth):
            if isinstance(value, dict):
                for key, child in value.items():
                    fields.append(path + '.' + str(key))
                    walk(child, path + '.' + str(key), depth + 1)
            elif isinstance(value, list):
                for i, child in enumerate(value):
                    fields.append(path + '[' + str(i) + ']')
                    walk(child, path + '[' + str(i) + ']', depth + 1)
        walk(data, 'payload', 0)
    if label == 'KnowledgeEntity': fields += ['kind', 'name']
    if label == 'FileObservation': fields += ['path']
    result = {'type':kind, 'id':record_id, 'storage':{'engine':'Relate', 'label':label,
              'properties':fields[field_offset:field_offset + limit], 'fields_total':len(fields),
              'next_field_offset':field_offset + limit if field_offset + limit < len(fields) else None},
              'note':'Locations describe stored data, not correctness. Nested payload fields are JSON paths; arrays use zero-based indices.'}
    connections = []
    for direction, pattern in [('outgoing', '(n)-[r]->(other)'), ('incoming', '(n)<-[r]-(other)')]:
        query = f'MATCH (n:{label} {{id:$id}}) MATCH {pattern} RETURN type(r) AS relation, labels(other) AS labels, other.id AS id'
        for row in store.db.execute(query, {'id':record_id}):
            connections.append({'direction':direction, 'relation':row['relation'], 'labels':row['labels'], 'id':row['id']})
    connections.sort(key=lambda x:(x['direction'], x['relation'], str(x['id'])))
    fingerprint = hashlib.sha256(json.dumps({'type':kind, 'id':record_id, 'fields':fields, 'connections':connections},
                                            sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode('utf-8')).hexdigest()
    if snapshot is not None and snapshot != fingerprint:
        raise ValueError('Record connections or fields changed since the previous page; restart inspection')
    result['snapshot'] = fingerprint
    result['connections'] = connections[link_offset:link_offset + limit]
    result['connections_total'] = len(connections)
    result['next_link_offset'] = link_offset + limit if link_offset + limit < len(connections) else None
    result['connections_truncated'] = result['next_link_offset'] is not None
    if isinstance(data, dict):
        for key in ('task_id','report_id','source_report_id','source_task_id','identity_id','source_identity_id','trigger_identity_id'):
            if key in data: result[key] = data[key]
    if label == 'Report':
        from .review import inspect_report
        review = inspect_report(store, record_id)
        result.update({'assertions':review['assertions'], 'reviews':review['reviews'], 'flags':review['flags']})
    elif label == 'Assertion' and data:
        from .review import report_summary, review_summaries
        result['relay_review'] = report_summary(review_summaries(store), data.get('source_report_id'))
    return result
