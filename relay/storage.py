"""Relate-backed, provenance-preserving task history.

One process must own a persistent store at a time. Callers should serialize
access to the connection, including all reads and writes.
"""
from __future__ import annotations

import json
from pathlib import Path

import relate


def _encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


class Storage:
    def __init__(self, path):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = relate.connect(str(path))
        # Explicit indexes make repeated identity lookups predictable as the
        # graph grows. These statements are idempotent on existing stores.
        for label in ('Task', 'Report', 'KnowledgeEntity', 'Assertion', 'Handoff'):
            self.db.execute(f'CREATE INDEX relay_{label.lower()}_id IF NOT EXISTS FOR (n:{label}) ON (n.id)')

    def close(self):
        self.db.close()

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        self.close()

    def _find(self, label, record_id):
        rows = list(self.db.execute(
            f"MATCH (n:{label} {{id: $id}}) RETURN n.payload AS payload LIMIT 1",
            {"id": record_id},
        ))
        return json.loads(rows[0]["payload"]) if rows else None

    def _put(self, label, record, *, task_required=True):
        if not isinstance(record, dict) or not isinstance(record.get("id"), str) or not record["id"]:
            raise ValueError("record requires a non-empty string id")
        if task_required and (not isinstance(record.get("task_id"), str) or not record["task_id"]):
            raise ValueError("record requires a non-empty task_id")
        if task_required and self.get_task(record["task_id"]) is None:
            raise ValueError("task does not exist")
        previous = self._find(label, record["id"])
        if previous is not None:
            if _encode(previous) != _encode(record):
                raise ValueError(f"{label} id already exists with different content")
            return previous
        payload = _encode(record)
        params = {"id": record["id"], "payload": payload, "task_id": record.get("task_id")}
        try:
            self.db.autocommit = False
            if task_required:
                self.db.execute(
                    f"MATCH (t:Task {{id: $task_id}}) CREATE (t)-[:HAS_{label.upper()}]->(n:{label} {{id: $id, payload: $payload}})",
                    params,
                )
            else:
                self.db.execute(f"CREATE (n:{label} {{id: $id, payload: $payload}})", params)
            if label == "Report":
                self._link_report(record)
                self._index_report(record)
            elif label == "Observation":
                self._link_observation(record)
            elif label == "Handoff":
                self._link_handoff(record)
            elif label == "Review":
                self.db.execute('MATCH (v:Review {id:$id}), (r:Report {id:$report_id}) CREATE (v)-[:REVIEWS]->(r)',
                                {'id':record['id'], 'report_id':record['report_id']})
            elif label == "Recovery":
                self.db.execute('MATCH (v:Recovery {id:$id}), (h:Handoff {id:$handoff_id}), (r:Report {id:$report_id}) CREATE (h)-[:HAS_RECOVERY]->(v)-[:CONFIRMS_SOURCE]->(r)',
                                {'id':record['id'], 'handoff_id':record['handoff_id'], 'report_id':record['report_id']})
            elif label == "Task" and isinstance(record.get("project"), str):
                self.db.execute(
                    "MATCH (t:Task {id: $task_id}) MERGE (p:Project {id: $project}) CREATE (p)-[:HAS_TASK]->(t)",
                    {"task_id": record["id"], "project": record["project"]},
                )
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        finally:
            self.db.autocommit = True
        return record

    def _link_report(self, report):
        for field, label, relationship in (("decisions", "Decision", "DESCRIBES"),
                                            ("blockers", "Blocker", "DESCRIBES"),
                                            ("files", "File", "REFERENCES"),
                                            ("changed_files", "File", "REFERENCES")):
            values = report.get(field, [])
            if not isinstance(values, list):
                raise ValueError(f"{field} must be a list")
            for index, value in enumerate(values):
                # Every claim belongs to its report; file paths are intentionally
                # scoped to a task to avoid cross-project path collisions.
                node_id = f"{report['id']}:{field}:{index}"
                self.db.execute(
                    f"MATCH (r:Report {{id: $report_id}}) CREATE (r)-[:{relationship}]->(:{label} {{id: $node_id, payload: $payload}})",
                    {"report_id": report["id"], "node_id": node_id, "payload": _encode(value)},
                )

    def create_task(self, task):
        if not isinstance(task, dict) or not task.get("objective"):
            raise ValueError("task requires an objective")
        return self._put("Task", task, task_required=False)

    def _link_observation(self, observation):
        snapshot = observation.get("snapshot", {})
        if not isinstance(snapshot, dict):
            raise ValueError("snapshot must be an object")
        changes = snapshot.get("changes", [])
        if not isinstance(changes, list):
            raise ValueError("snapshot changes must be a list")
        for index, change in enumerate(changes):
            if not isinstance(change, dict) or not isinstance(change.get("path"), str):
                raise ValueError("snapshot change must contain a path")
            self.db.execute(
                "MATCH (o:Observation {id: $observation_id}) CREATE (o)-[:OBSERVED_FILE]->(:FileObservation {id: $id, path: $path, payload: $payload})",
                {"observation_id": observation["id"], "id": f"{observation['id']}:file:{index}", "path": change["path"], "payload": _encode(change)},
            )

    def _link_handoff(self, handoff):
        """Link exact, task-scoped source records included in the handoff.

        Missing references or evidence from a different task are rejected in the
        same transaction as handoff creation, so a broken handoff is not saved.
        Older handoffs without explicit references remain readable.
        """
        for field, label in (("report_ids", "Report"), ("observation_ids", "Observation"), ("direction_ids", "Direction")):
            ids = handoff.get(field, [])
            if not isinstance(ids, list) or any(not isinstance(x, str) or not x for x in ids):
                raise ValueError(f"{field} must contain non-empty string ids")
            if len(ids) != len(set(ids)):
                raise ValueError(f"{field} must not contain duplicates")
            for evidence_id in ids:
                evidence = self._find(label, evidence_id)
                if evidence is None or evidence.get("task_id") != handoff["task_id"]:
                    raise ValueError(f"{field} references missing or unrelated evidence: {evidence_id}")
                self.db.execute(
                    f"MATCH (h:Handoff {{id: $handoff_id}}), (e:{label} {{id: $evidence_id}}) CREATE (h)-[:INCLUDES]->(e)",
                    {"handoff_id": handoff["id"], "evidence_id": evidence_id},
                )
        assertion_ids = handoff.get('related_assertion_ids', [])
        if not isinstance(assertion_ids, list) or any(not isinstance(x, str) or not x for x in assertion_ids) or len(assertion_ids) != len(set(assertion_ids)):
            raise ValueError('related_assertion_ids must contain unique nonempty string ids')
        if assertion_ids:
            from .knowledge import related_context
            related = related_context(self, handoff['task_id'], depth=2, limit=100)
            allowed = {hop['assertion']['id'] for match in related['matches'] for hop in match['path']}
            if not set(assertion_ids).issubset(allowed):
                raise ValueError('Handoff references unrelated or missing assertions')
        for assertion_id in assertion_ids:
            self.db.execute('MATCH (h:Handoff {id:$handoff_id}), (a:Assertion {id:$assertion_id}) CREATE (h)-[:INCLUDES]->(a)',
                            {'handoff_id':handoff['id'], 'assertion_id':assertion_id})

    def add_report(self, report):
        return self._put("Report", report)

    def add_review(self, review):
        report = self._find('Report', review.get('report_id'))
        if report is None:
            raise ValueError('Report not found')
        if review.get('decision') not in ('approved', 'rejected', 'needs_changes'):
            raise ValueError('decision must be approved, rejected, or needs_changes')
        if not isinstance(review.get('reviewer'), str) or not review['reviewer'].strip():
            raise ValueError('reviewer is required')
        if not isinstance(review.get('reason'), str) or not review['reason'].strip():
            raise ValueError('review reason is required')
        review['task_id'] = report['task_id']
        return self._put('Review', review)

    def add_recovery(self, record):
        handoff = self.get_handoff(record.get('handoff_id'))
        report = self._find('Report', record.get('report_id'))
        if handoff is None or report is None or handoff['task_id'] != report['task_id']:
            raise ValueError('Handoff and report must exist in the same task')
        if not isinstance(record.get('confirmed_by'), str) or not record['confirmed_by'].strip():
            raise ValueError('confirmed_by is required')
        record['task_id'] = handoff['task_id']
        return self._put('Recovery', record)

    def _index_report(self, report):
        from .knowledge import ingest_report
        ingest_report(self, report)
        self.db.execute('MATCH (r:Report {id:$id}) CREATE (r)-[:KNOWLEDGE_INDEXED]->(:KnowledgeIndex {id:$id})', {'id':report['id']})

    def index_existing_reports(self):
        """Index old reports one transaction at a time; never rewrite source data."""
        reports = [json.loads(row['payload']) for row in self.db.execute('MATCH (r:Report) RETURN r.payload AS payload')]
        result = {'indexed':0, 'already_indexed':0, 'failed':[]}
        for report in reports:
            marked = list(self.db.execute('MATCH (r:Report {id:$id})-[:KNOWLEDGE_INDEXED]->(i:KnowledgeIndex) RETURN i.id AS id', {'id':report['id']}))
            if marked:
                result['already_indexed'] += 1
                continue
            try:
                self.db.autocommit = False
                self._index_report(report)
                self.db.commit()
                result['indexed'] += 1
            except Exception as exc:
                self.db.rollback()
                result['failed'].append({'report_id':report.get('id'), 'error':str(exc)})
            finally:
                self.db.autocommit = True
        return result

    def add_observation(self, observation):
        return self._put("Observation", observation)

    def save_handoff(self, handoff):
        return self._put("Handoff", handoff)

    def add_direction(self, direction):
        return self._put("Direction", direction)

    def get_task(self, task_id):
        return self._find("Task", task_id)

    def get_handoff(self, handoff_id):
        return self._find("Handoff", handoff_id)

    def list_tasks(self):
        rows = self.db.execute("MATCH (t:Task) RETURN t.payload AS payload")
        return sorted((json.loads(row["payload"]) for row in rows), key=lambda r: (r.get("created_at", ""), r["id"]))

    def task_context(self, task_id):
        task = self.get_task(task_id)
        if task is None:
            return None
        result = {"task": task}
        for label, key in (("Report", "reports"), ("Observation", "observations"), ("Handoff", "handoffs"), ("Direction", "directions"), ("Review", "reviews")):
            rows = self.db.execute(
                f"MATCH (t:Task {{id: $id}})-[:HAS_{label.upper()}]->(n:{label}) RETURN n.payload AS payload",
                {"id": task_id},
            )
            result[key] = sorted((json.loads(row["payload"]) for row in rows), key=lambda r: (r.get("created_at", ""), r["id"]))
        from .review import report_summary, review_summaries
        reviews = review_summaries(self, task_id)
        for report in result['reports']:
            report['relay_review'] = report_summary(reviews, report['id'])
        from .review import enrich_handoff
        all_reviews = review_summaries(self) if result['handoffs'] else reviews
        result['handoffs'] = [enrich_handoff(self, h, all_reviews) for h in result['handoffs']]
        return result
