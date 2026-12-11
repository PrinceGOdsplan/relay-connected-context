# Relay

Local graph-backed handoffs for coding agents.

## Install and try

Requires Python 3.10+, Git, and a compatible `relate-db` wheel.

```sh
python -m venv .venv
```

Activate with `.\.venv\Scripts\Activate.ps1` in Windows PowerShell or `source .venv/bin/activate` on macOS/Linux. If PowerShell blocks activation, set the path for this terminal: `$env:Path = (Resolve-Path .\.venv\Scripts).Path + ';' + $env:Path`.

```sh
python -m pip install .
python examples/demo_seed.py
cd "DEMO_PROJECT_PATH"
relay dashboard
```

Use the `project` path printed by the fixture. Select **Show graph**, then **View source report**. To verify persistence:

```sh
relay down
relay graph --depth 2
relay down
```

Windows launcher: extract the source ZIP, run **Install Relay.cmd**, then **Launch Relay.cmd**. Windows was tested; macOS/Linux were not verified.

## Relate

Relay uses one persistent embedded Relate directory per Git project at `.relay/graph`. It links tasks, rules, dependencies, files, reports and handoffs, and keeps that context across sessions. Graph edges link back to their source report. Agent reports and Git observations are labeled separately.

The fixture uses synthetic data and requires no model API key. Keep `.relay` out of Git; it contains local credentials.

## Guides

- [User guide](docs/USER-GUIDE.md)
- [CLI reference](docs/CLI.md)
- [MCP setup](docs/MCP.md)
- [Troubleshooting](docs/TROUBLESHOOTING.md)

## AI disclosure

I designed Relay’s product direction and workflow. I used AI tools, including OpenAI Codex and Cursor, to assist with development and testing, and ChatGPT to help verify and prepare the demo.

## Tests

```sh
python -m unittest discover -s tests -v
```
