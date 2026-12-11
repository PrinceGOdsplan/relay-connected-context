"""Explicit bounded text ingestion; no free-text relationship inference."""
import hashlib
from pathlib import Path, PurePosixPath

MAX_DOCUMENT_BYTES = 256 * 1024
MAX_DOCUMENTS = 8


def validate_documents(value):
    if not isinstance(value, list) or len(value) > MAX_DOCUMENTS:
        raise ValueError('documents must be a list of at most 8 documents')
    result = []
    for doc in value:
        if not isinstance(doc, dict) or not isinstance(doc.get('path'), str) or not isinstance(doc.get('text'), str):
            raise ValueError('each document needs a project-relative path and text')
        path = doc['path'].replace('\\', '/')
        p = PurePosixPath(path)
        if not path or p.is_absolute() or '..' in p.parts or ':' in path or p.parts[0].casefold() == '.relay':
            raise ValueError('document path must be inside the project')
        data = doc['text'].encode('utf-8')
        if len(data) > MAX_DOCUMENT_BYTES:
            raise ValueError('document exceeds 256 KiB')
        digest = hashlib.sha256(data).hexdigest()
        if 'sha256' in doc and doc['sha256'] != digest:
            raise ValueError('document content hash does not match')
        section = doc.get('section')
        if section is not None and (not isinstance(section, str) or len(section) > 500):
            raise ValueError('document section must be a string of at most 500 characters')
        item = {'path':str(p), 'text':doc['text'], 'sha256':digest,
                'source':'submitted content; unverified'}
        if section: item['section'] = section
        result.append(item)
    return result


def read_project_document(repo, path):
    root = Path(repo).resolve()
    supplied = Path(path)
    candidate = supplied if supplied.is_absolute() else root / supplied
    try:
        relative = candidate.absolute().relative_to(root)
    except ValueError as exc:
        raise ValueError('document must be inside the project') from exc
    if '..' in relative.parts:
        raise ValueError('document must be inside the project')
    current = root
    for part in relative.parts:
        current = current / part
        if current.is_symlink():
            raise ValueError('symlinked documents are not supported')
    resolved = candidate.resolve(strict=True)
    if not resolved.is_relative_to(root) or any(part.casefold() == '.relay' for part in relative.parts):
        raise ValueError('document must be outside Relay private storage and inside the project')
    if not resolved.is_file() or resolved.stat().st_size > MAX_DOCUMENT_BYTES:
        raise ValueError('document must be a regular file no larger than 256 KiB')
    try:
        text = resolved.read_bytes().decode('utf-8')
    except UnicodeError as exc:
        raise ValueError('document must be UTF-8 text') from exc
    return validate_documents([{'path':relative.as_posix(), 'text':text}])[0]
