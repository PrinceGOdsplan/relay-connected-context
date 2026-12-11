"""Local presentation policy; not an authorization boundary."""
import json
import os
import tempfile

MODES = ('warn', 'exclude', 'require_explicit')


def get_policy(directory):
    path = directory / 'policy.json'
    if not path.exists():
        return 'warn'
    value = json.loads(path.read_text(encoding='utf-8'))
    if value.get('review_policy') not in MODES:
        raise ValueError('Invalid stored review policy')
    return value['review_policy']


def set_policy(directory, mode):
    if mode not in MODES:
        raise ValueError('review_policy must be warn, exclude or require_explicit')
    name = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=directory, delete=False) as out:
            name = out.name
            json.dump({'review_policy':mode}, out)
        os.replace(name, directory / 'policy.json')
    finally:
        if name and os.path.exists(name): os.unlink(name)
    return {'review_policy':mode, 'note':'Retrieval preference, not access control. Review tools retain access to source history.'}


def excluded_reports(store, mode, explicit=False):
    if mode == 'warn' or (mode == 'require_explicit' and explicit):
        return set()
    from .review import review_summaries
    return {key for key, value in review_summaries(store).items() if value['status'] == 'rejected'}


def filter_context(context, excluded):
    if not excluded: return context
    result = dict(context)
    result['reports'] = [r for r in context['reports'] if r['id'] not in excluded]
    # A historical handoff can contain text from sources that were later
    # rejected; do not expose its embedded markdown in filtered context.
    result['handoffs'] = [h for h in context['handoffs'] if h.get('report_ids') and not excluded.intersection(h.get('current_reviews', {}))]
    result['policy_excluded_reports'] = len(context['reports']) - len(result['reports'])
    return result


def filter_related(result, excluded):
    if not excluded: return result
    result = dict(result)
    result['matches'] = [m for m in result['matches'] if all(h['assertion']['source_report_id'] not in excluded for h in m['path'])]
    result['policy_note'] = 'Paths containing rejected reports were omitted; pagination may contain fewer results.'
    return result
