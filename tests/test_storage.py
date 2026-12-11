import tempfile
import unittest
from pathlib import Path

from relay.storage import Storage


class StorageTest(unittest.TestCase):
    def test_real_persistence_isolation_and_idempotency(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "graph"
            with Storage(path) as store:
                store.create_task({"id": "one", "objective": "fix login"})
                store.create_task({"id": "two", "objective": "other"})
                report = {"id": "r1", "task_id": "one", "summary": "worked", "decisions": ["keep API"], "blockers": ["test fails"], "files": ["auth.py"]}
                store.add_report(report)
                store.add_report(report)
                store.add_report({"id": "r2", "task_id": "two", "summary": "unrelated"})
                store.add_observation({"id": "o1", "task_id": "one", "snapshot": {"branch": "main"}})
                store.save_handoff({"id": "h1", "task_id": "one", "markdown": "hello"})
                with self.assertRaises(ValueError):
                    store.add_report({**report, "summary": "different"})
                with self.assertRaises(ValueError):
                    store.add_report({"id": "orphan", "task_id": "missing"})
            with Storage(path) as reopened:
                context = reopened.task_context("one")
                self.assertEqual([r["id"] for r in context["reports"]], ["r1"])
                self.assertEqual(context["observations"][0]["snapshot"]["branch"], "main")
                self.assertEqual(reopened.get_handoff("h1")["markdown"], "hello")
                self.assertIsNone(reopened.task_context("missing"))
                rows = list(reopened.db.execute("MATCH (:Task {id: 'one'})-[:HAS_REPORT]->(:Report)-[:DESCRIBES]->(n:Decision) RETURN n.payload AS payload"))
                self.assertEqual(len(rows), 1)

    def test_invalid_report_rolls_back(self):
        with Storage(":memory:") as store:
            store.create_task({"id": "t", "objective": "test"})
            with self.assertRaises(ValueError):
                store.add_report({"id": "bad", "task_id": "t", "decisions": "not a list"})
            self.assertEqual(store.task_context("t")["reports"], [])

    def test_handoff_links_and_rejects_unrelated_evidence(self):
        with Storage(":memory:") as store:
            store.create_task({"id": "t", "objective": "one"})
            store.create_task({"id": "other", "objective": "two"})
            store.add_report({"id": "r", "task_id": "t"})
            store.add_report({"id": "foreign", "task_id": "other"})
            store.add_observation({"id": "o", "task_id": "t"})
            handoff = {"id": "h", "task_id": "t", "report_ids": ["r"], "observation_ids": ["o"]}
            store.save_handoff(handoff)
            rows = list(store.db.execute("MATCH (:Handoff {id: 'h'})-[:INCLUDES]->(e) RETURN e.id AS id"))
            self.assertEqual({row["id"] for row in rows}, {"r", "o"})
            with self.assertRaises(ValueError):
                store.save_handoff({"id": "bad", "task_id": "t", "report_ids": ["r", "foreign"]})
            self.assertIsNone(store.get_handoff("bad"))
            with self.assertRaises(ValueError):
                store.save_handoff({"id": "missing", "task_id": "t", "observation_ids": ["absent"]})
            self.assertIsNone(store.get_handoff("missing"))

    def test_project_and_observed_file_are_graph_relationships(self):
        with Storage(":memory:") as store:
            store.create_task({"id": "t", "objective": "one", "project": "/repo"})
            store.add_observation({"id": "o", "task_id": "t", "snapshot": {"changes": [{"path": "auth.py", "status": " M"}]}})
            rows = list(store.db.execute("MATCH (p:Project)-[:HAS_TASK]->(:Task {id:'t'})-[:HAS_OBSERVATION]->(:Observation)-[:OBSERVED_FILE]->(f:FileObservation) RETURN p.id AS project, f.path AS path"))
            self.assertEqual([(r["project"], r["path"]) for r in rows], [("/repo", "auth.py")])


if __name__ == "__main__":
    unittest.main()
