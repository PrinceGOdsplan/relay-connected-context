"""Opt-in Cursor afterAgentResponse adapter. Reads only the delivered JSON event."""
import argparse
import hashlib
import json
import os
import sys

from .mcp_server import service_request

MAX_RESPONSE_CHARS = 48000


def make_report(event, task_id):
    """Return a report from Cursor's visible response; never read transcript_path."""
    if not isinstance(event, dict) or event.get('hook_event_name', 'afterAgentResponse') != 'afterAgentResponse':
        raise ValueError('Expected an afterAgentResponse event')
    text = event.get('text')
    if not isinstance(text, str) or not text.strip():
        raise ValueError('Cursor response text is missing or empty')
    if len(text) > MAX_RESPONSE_CHARS:
        raise ValueError('Cursor response exceeds the size limit and was not captured')
    if not isinstance(task_id, str) or not task_id.strip():
        raise ValueError('A Relay task ID is required')
    result = {'task_id': task_id, 'summary': text, 'agent': 'cursor',
              'source': 'cursor_afterAgentResponse',
              'capture_note': 'Raw visible response, not a structured summary; claims are unverified.'}
    conversation = event.get('conversation_id')
    generation = event.get('generation_id')
    if isinstance(conversation, str) and conversation and isinstance(generation, str) and generation:
        # Include the response to avoid conflating distinct outputs in one generation.
        key = json.dumps([task_id, conversation, generation, text], ensure_ascii=False).encode('utf-8')
        result['id'] = 'cursor-' + hashlib.sha256(key).hexdigest()
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--task', required=True, help='Relay task ID for this project hook')
    parser.add_argument('--token-file', required=True, help='Path to Relay project token')
    parser.add_argument('--url', default='http://127.0.0.1:8765')
    args = parser.parse_args()
    try:
        event = json.load(sys.stdin)
        report = make_report(event, args.task)
        os.environ['RELAY_TOKEN_FILE'] = args.token_file
        os.environ.pop('RELAY_TOKEN', None)
        os.environ['RELAY_URL'] = args.url
        service_request('POST', '/report', payload=report)
    except (ValueError, OSError, RuntimeError, json.JSONDecodeError) as exc:
        # Hooks should not prevent the developer's agent turn from completing.
        print('Relay Cursor hook: ' + str(exc), file=sys.stderr)
    print('{}')


if __name__ == '__main__':
    main()
