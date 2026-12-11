"""Discover clients and add a project-scoped MCP entry on request.

These functions never modify global agent settings or enable approvals. A saved
entry is only configuration, not proof the agent loaded or used the server.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
import tempfile
import hashlib
from pathlib import Path


def _entry(repo, port, agent=None, token_file=None):
    executable = Path(sys.executable)
    if executable.name.lower() == 'pythonw.exe':
        executable = executable.with_name('python.exe')
    return {
        'command': str(executable),
        'args': ['-m', 'relay.mcp_server'],
        'env': {
            'RELAY_TOKEN_FILE': str(token_file or (Path(repo).resolve() / '.relay' / 'token')),
            'RELAY_URL': f'http://127.0.0.1:{int(port)}',
            **({'RELAY_AGENT': agent} if agent else {}),
        },
    }


def _toml_string(value):
    # JSON basic strings are valid TOML basic strings and escape Windows paths.
    return json.dumps(value, ensure_ascii=False)


def _codex_section(repo, port, token_file=None):
    entry = _entry(repo, port, 'codex', token_file)
    return ('[mcp_servers.relay]\n'
            f'command = {_toml_string(entry["command"])}\n'
            'args = ["-m", "relay.mcp_server"]\n'
            '[mcp_servers.relay.env]\n'
            f'RELAY_TOKEN_FILE = {_toml_string(entry["env"]["RELAY_TOKEN_FILE"])}\n'
            f'RELAY_URL = {_toml_string(entry["env"]["RELAY_URL"])}\n'
            'RELAY_AGENT = "codex"\n')


def _config_path(agent, repo):
    root = Path(repo).resolve()
    if agent == 'cursor':
        return root / '.cursor' / 'mcp.json'
    if agent == 'codex':
        return root / '.codex' / 'config.toml'
    if agent == 'claude':
        return root / '.mcp.json'
    raise ValueError('Choose codex, cursor, claude or generic')


def _atomic_write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    # Replace only the file read by this setup operation, not unrelated settings.
    name = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent,
                                         prefix='.relay-config-', delete=False) as stream:
            name = stream.name
            stream.write(text)
        os.replace(name, path)
    finally:
        if name and os.path.exists(name):
            os.unlink(name)


def _codex_existing(text):
    try:
        import tomllib
    except ImportError:
        # Conservative fallback on Python 3.10: refuse any apparent Relay section.
        if re.search(r'(?m)^\s*\[\s*mcp_servers\s*\.\s*["\']?relay["\']?', text):
            return 'unknown'
        return None
    try:
        data = tomllib.loads(text)
    except ValueError as exc:
        raise ValueError('Existing Codex config is invalid; fix it before connecting Relay') from exc
    servers = data.get('mcp_servers', {})
    if not isinstance(servers, dict):
        raise ValueError('Existing Codex mcp_servers setting is not a table')
    return servers.get('relay')


def _recognized_identity(entry, repo, port, agent):
    """Recognize only our unchanged configuration backed by an active credential."""
    if not isinstance(entry, dict) or not isinstance(entry.get('env'), dict):
        return None
    token_value = entry['env'].get('RELAY_TOKEN_FILE')
    if not isinstance(token_value, str): return None
    token = Path(token_value)
    directory = Path(repo).resolve() / '.relay' / 'identities'
    if token.is_symlink() or token.parent.is_symlink() or token.parent != directory or token.suffix != '.token': return None
    if len(token.stem) != 32 or any(c not in '0123456789abcdef' for c in token.stem): return None
    metadata = token.with_suffix('.json')
    if metadata.is_symlink(): return None
    try:
        record = json.loads(metadata.read_text(encoding='utf-8'))
        digest = hashlib.sha256(token.read_text(encoding='utf-8').encode()).hexdigest()
        if record.get('id') != token.stem or record.get('revoked') is True or record.get('sha256') != digest:
            return None
        if entry != _entry(repo, port, agent, token): return None
        return {'id':record['id'], 'name':record.get('name'), 'token_file':str(token)}
    except (OSError, ValueError, AttributeError):
        return None


def _new_identity(repo, agent):
    directory = Path(repo).resolve() / '.relay'
    if directory.is_symlink() or (directory / 'identities').is_symlink():
        raise ValueError('Refusing to use symlinked Relay private storage')
    directory.mkdir(exist_ok=True)
    ignore = directory / '.gitignore'
    try:
        with ignore.open('x', encoding='utf-8') as stream: stream.write('*\n')
    except FileExistsError:
        pass
    from .identities import create_identity
    return create_identity(directory, agent)


def _fallback_codex_entry(text, repo, port):
    if _codex_section(repo, port).strip() in text:
        return _entry(repo, port, 'codex')
    directory = Path(repo).resolve() / '.relay' / 'identities'
    if directory.is_dir() and not directory.is_symlink():
        for token in directory.glob('*.token'):
            candidate = _entry(repo, port, 'codex', token)
            if _codex_section(repo, port, token).strip() in text and _recognized_identity(candidate, repo, port, 'codex'):
                return candidate
    return 'unknown'


def configure_agent(agent, repo, port=8765):
    """Add a Relay MCP entry to a project config, preserving existing settings.

    An existing differing Relay entry is never overwritten; the caller must
    resolve that conflict. Returns the path and next steps.
    """
    path = _config_path(agent, repo)
    if path.is_symlink() or path.parent.is_symlink():
        raise ValueError('Refusing to modify a symlinked agent configuration')
    legacy = _entry(repo, port, agent)
    if agent in ('cursor', 'claude'):
        try:
            config = json.loads(path.read_text(encoding='utf-8-sig')) if path.exists() else {}
        except (ValueError, UnicodeError) as exc:
            raise ValueError('Existing MCP config is not valid JSON; it was not changed') from exc
        if not isinstance(config, dict) or not isinstance(config.get('mcpServers', {}), dict):
            raise ValueError('Existing MCP config must contain an mcpServers object')
        servers = config.setdefault('mcpServers', {})
        previous = servers.get('relay')
        existing_identity = _recognized_identity(previous, repo, port, agent)
        if previous is not None and previous != legacy and existing_identity is None:
            raise ValueError('A different Relay entry already exists; review it manually')
        if existing_identity is None:
            identity = _new_identity(repo, agent)
            servers['relay'] = _entry(repo, port, agent, identity['token_file'])
            try:
                _atomic_write(path, json.dumps(config, ensure_ascii=False, indent=2) + '\n')
            except Exception:
                token = Path(identity['token_file'])
                token.unlink(missing_ok=True); token.with_suffix('.json').unlink(missing_ok=True)
                raise
        else:
            identity = existing_identity
    else:
        text = path.read_text(encoding='utf-8') if path.exists() else ''
        previous = _codex_existing(text)
        if previous == 'unknown':
            previous = _fallback_codex_entry(text, repo, port)
        existing_identity = _recognized_identity(previous, repo, port, agent)
        if previous is not None and previous != legacy and existing_identity is None:
            raise ValueError('A different or unreadable Codex Relay entry already exists; review it manually')
        if previous == legacy and text.count(_codex_section(repo, port)) != 1:
            raise ValueError('Existing Relay configuration is not in the generated format; review it manually')
        if existing_identity is None:
            identity = _new_identity(repo, agent)
            section = _codex_section(repo, port, identity['token_file'])
            updated = text.replace(_codex_section(repo, port), section, 1) if previous else text.rstrip() + ('\n\n' if text.strip() else '') + section
            try:
                _atomic_write(path, updated)
            except Exception:
                token = Path(identity['token_file'])
                token.unlink(missing_ok=True); token.with_suffix('.json').unlink(missing_ok=True)
                raise
        else:
            identity = existing_identity
    return {'agent': agent, 'configured': True, 'path': str(path),
            'identity_id':identity['id'],
            'connection_verified': False,
            'next_step': ('Trust this project and open a new Codex session; then ask the agent to use Relay.' if agent == 'codex'
                          else 'Open this project in your agent, approve Relay if prompted, and start a new session.')}


def detect_agents(repo, port=8765):
    """Report installation and project config, without claiming a live connection."""
    result = []
    for agent in ('codex', 'cursor', 'claude'):
        path = _config_path(agent, repo)
        status = 'not configured'
        if path.exists():
            try:
                if agent in ('cursor', 'claude'):
                    value = json.loads(path.read_text(encoding='utf-8-sig')).get('mcpServers', {}).get('relay')
                else:
                    text = path.read_text(encoding='utf-8')
                    value = _codex_existing(text)
                    if value == 'unknown':
                        value = _fallback_codex_entry(text, repo, port)
                if value is not None:
                    status = 'configured' if value == _entry(repo, port, agent) or _recognized_identity(value, repo, port, agent) else 'different Relay configuration'
            except (ValueError, OSError, AttributeError):
                status = 'config unreadable'
        result.append({'agent': agent, 'installed': bool(shutil.which(agent)), 'configuration': status,
                       'connection_verified': False, 'path': str(path)})
    return result


def generic_config(repo, port):
    """Create an identity and return a portable entry without modifying client settings."""
    identity = _new_identity(repo, 'generic')
    return {'mcpServers': {'relay': _entry(repo, port, 'generic', identity['token_file'])}}
