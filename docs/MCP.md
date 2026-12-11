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

Use the Python environment with Relay installed and the project’s loopback URL from `relay init`. Set an absolute token-file path and keep the token private.

| Tool | Action |
| --- | --- |
| `list_tasks` / `get_task_context` | Find a task and read its context. |
| `report_progress` | Save a report. |
| `get_graph` / `get_related_context` | Follow task relationships and their report IDs. |
| `get_source_report` | Read a relationship’s source. |
| `create_handoff` / `get_handoff` | Save or retrieve a handoff. |
| `review_report` / `record_review` | Inspect or record a review decision. |

## Example agent instructions

“Use `list_tasks` to find the task and `get_task_context` to read the task reports. If you have a handoff ID, call `get_handoff`. After a milestone, call `report_progress` with what changed, the evidence, and the next step.”
