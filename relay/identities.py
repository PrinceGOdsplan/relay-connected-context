"""Optional per-agent local credentials, distinct from the project admin token."""
import hashlib
import json
import os
import secrets
import uuid
from pathlib import Path


def create_identity(directory, name):
    if not isinstance(name, str) or not name.strip() or len(name) > 100:
        raise ValueError('Identity name must be 1 to 100 characters')
    identity_id = uuid.uuid4().hex
    secret = secrets.token_urlsafe(32)
    agent_dir = directory / 'identities'
    agent_dir.mkdir(exist_ok=True)
    token_path = agent_dir / (identity_id + '.token')
    metadata_path = agent_dir / (identity_id + '.json')
    fd = os.open(str(token_path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f: f.write(secret)
        with metadata_path.open('x', encoding='utf-8') as f:
            json.dump({'id':identity_id, 'name':name.strip(), 'sha256':hashlib.sha256(secret.encode()).hexdigest()}, f)
    except Exception:
        token_path.unlink(missing_ok=True)
        raise
    return {'id':identity_id, 'name':name.strip(), 'token_file':str(token_path),
            'note':'Configure this agent with RELAY_TOKEN_FILE. This identifies possession of this local credential, not a human identity.'}


def authenticate(directory, token):
    digest = hashlib.sha256(token.encode()).hexdigest()
    agent_dir = directory / 'identities'
    if not agent_dir.exists(): return None
    for path in agent_dir.glob('*.json'):
        record = json.loads(path.read_text(encoding='utf-8'))
        if record.get('revoked') is not True and secrets.compare_digest(record.get('sha256', ''), digest):
            return {'id':record['id'], 'name':record['name']}
    return None


def revoke_identity(directory, identity_id):
    if not isinstance(identity_id, str) or len(identity_id) != 32 or any(c not in '0123456789abcdef' for c in identity_id):
        raise ValueError('Invalid identity ID')
    path = directory / 'identities' / (identity_id + '.json')
    if not path.is_file(): raise ValueError('Identity not found')
    record = json.loads(path.read_text(encoding='utf-8'))
    record['revoked'] = True
    from .onboarding import _atomic_write
    _atomic_write(path, json.dumps(record))
    return {'id':identity_id, 'revoked':True}
