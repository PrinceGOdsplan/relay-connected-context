import unittest
from relay.cursor_hook import make_report


class CursorHookTest(unittest.TestCase):
    def test_explicit_raw_response_and_retry_id(self):
        event = {'hook_event_name':'afterAgentResponse', 'text':'Finished task',
                 'conversation_id':'c1', 'generation_id':'g1',
                 'transcript_path':'never-open-this', 'user_email':'not-recorded'}
        report = make_report(event, 't1')
        self.assertEqual(report['summary'], 'Finished task')
        self.assertEqual(report['id'], make_report(event, 't1')['id'])
        self.assertNotIn('transcript_path', report)
        self.assertNotIn('user_email', report)
        self.assertEqual(report['source'], 'cursor_afterAgentResponse')

    def test_reject_wrong_event_empty_and_oversized(self):
        for event in ({'hook_event_name':'afterAgentThought','text':'private'},
                      {'text':''}, {'text':'x'*48001}):
            with self.assertRaises(ValueError):
                make_report(event, 't1')

    def test_missing_ids_not_fabricated(self):
        self.assertNotIn('id', make_report({'text':'hello'}, 't1'))
