# MCP setup

In the Git project:

```sh
relay connect cursor
relay status
```

Use `relay connect codex`, `relay connect claude`, or `relay connect generic` for another client. Reopen the project and enable Relay in the client. `relay status` shows whether initialization was observed.

## Manual stdio configuration

```json
{
  "mcpServers": {
    "relay": {
      "command": "python",
      "args": ["-m", "relay.mcp_server"],
      "env": {
        "RELAY_TOKEN_FILE": "ABSOLUTE_PATH_TO_LOCAL_TOKEN_FILE",
        "RELAY_URL": "http://127.0.0.1:8765"
      }
    }
  }
}
```

Use the Python environment with Relay installed and the project’s actual loopback URL. Keep token files private.

| Tool | Action |
| --- | --- |
| `get_task_context` | Read the current task context. |
| `report_progress` | Save a report. |
| `get_related_context` | Follow connected context. |
| `get_source_report` | Read a relationship’s source. |
| `create_handoff` / `get_handoff` | Save or retrieve a handoff. |
