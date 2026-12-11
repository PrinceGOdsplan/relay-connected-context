"""Install the bundled skill to a project's supported discovery directory."""
from importlib import resources
from pathlib import Path


def install_skill(repo, agent):
    if agent not in ('codex', 'cursor', 'claude'):
        raise ValueError('Choose codex, cursor or claude')
    base = {'codex': '.agents', 'cursor': '.cursor', 'claude': '.claude'}[agent]
    root = Path(repo).resolve()
    target_dir = root / base / 'skills' / 'relay'
    for component in (root / base, root / base / 'skills', target_dir):
        if component.is_symlink():
            raise ValueError('Refusing to write through a symlinked skill directory')
    source = resources.files('relay').joinpath('skills', 'relay', 'SKILL.md').read_text(encoding='utf-8')
    target = target_dir / 'SKILL.md'
    if target.is_symlink():
        raise ValueError('Refusing to replace a symlinked skill')
    if target.exists():
        if target.read_text(encoding='utf-8') != source:
            raise ValueError('A different Relay skill exists here; review it before replacing it')
        return {'agent': agent, 'path': str(target), 'installed': True, 'already_present': True}
    target_dir.mkdir(parents=True, exist_ok=True)
    with target.open('x', encoding='utf-8', newline='\n') as stream:
        stream.write(source)
    return {'agent': agent, 'path': str(target), 'installed': True, 'already_present': False,
            'next_step': 'Start a new agent session. Relay must also be installed; enable MCP or use the CLI fallback. Automatic skill use depends on the host.'}
