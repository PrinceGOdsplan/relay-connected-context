import unittest

from relay.search import search_context
from relay.storage import Storage


class SearchTest(unittest.TestCase):
    def test_targeted_search_and_task_isolation(self):
        with Storage(':memory:') as db:
            db.create_task({'id': 'a', 'objective': 'Login'})
            db.create_task({'id': 'b', 'objective': 'Payments'})
            db.add_report({'id': 'r1', 'task_id': 'a', 'summary': 'Token expiration', 'decisions': ['Use UTC'], 'changed_files': ['auth/token.py']})
            db.add_report({'id': 'r2', 'task_id': 'b', 'summary': 'Token expiration', 'changed_files': ['payments.py']})
            result = search_context(db, query='utc', task_id='a')
            self.assertEqual([m['report']['id'] for m in result['matches']], ['r1'])
            result = search_context(db, query='token', file_path='auth\\token.py')
            self.assertEqual([m['report']['id'] for m in result['matches']], ['r1'])
            self.assertEqual(search_context(db, query='utc', task_id='b')['matches'], [])
            with self.assertRaises(ValueError):
                search_context(db)


if __name__ == '__main__':
    unittest.main()
