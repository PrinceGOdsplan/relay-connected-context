# Connecting an agent to Relay

The MCP adapter runs as a subprocess of your agent and connects to the running
local Relay service. Its tools include `list_tasks`, `report_progress`, `get_task_context`,
`find_entities`, `get_related_context`, `get_source_report`, `get_graph`, `review_report`, `record_review`, `prepare_review`, `track_information`, `find_handoff_sources`, `confirm_handoff_source`,
`create_handoff`, and `get_handoff`. `get_graph` returns a bounded task-centered
view with source report IDs; relationships are agent-reported claims. Reports may
include explicitly supplied text documents, which become searchable and available
to connected agents. Configure it once per agent; MCP support
does not guarantee the agent will call a tool after each turn.

`review_report` describes how a report is stored and shows automatic flags and
recorded decisions. `record_review` requires a decision, reviewer name, and reason.
Reviewer names are self-reported, not authenticated identities. Decisions do not
remove rejected reports from search or handoffs and do not prove their contents.
Report context, search results, graph claims and handoffs expose the latest
available review decision. Old handoffs lacking explicit source IDs cannot be
fully annotated. `track_information` reports where a record is stored and its
bounded adjacent graph links without claiming inferred provenance.

Run `relay connect codex` or `relay connect cursor` in your project to set up a
project-scoped entry, then follow the displayed trust/enable instructions.
Existing conflicting Relay entries are not overwritten. Start a fresh agent
session and check `relay status` for a recorded MCP initialization. This does
not prove the agent will call reporting tools. If you configure manually, make
Relay's local bearer token available to the agent
process through `RELAY_TOKEN` or `RELAY_TOKEN_FILE`. Prefer a token file with
restricted filesystem permissions over committing a token into project config.
The token file contains only the token; do not commit it. Relay now chooses a
project-specific port; use the URL reported by `relay init` when configuring
manually. Only loopback HTTP URLs are accepted.

For an MCP client with a JSON server configuration (such as Cursor), the shape
is:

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

Install Relay in the Python environment used by the client, or otherwise make
the `relay` package available on its Python import path. Replace the token file
path with your local path. Exact configuration location, Python executable and
client approvals vary by agent and installation. Test tool discovery in each
client. Keep the service on loopback and its token private.

To verify, ask the first agent to use `report_progress` with the active task ID,
a concise summary, and relevant decisions, blockers, next steps and file paths.
Then ask a second connected agent to use `get_task_context` for that task. The
returned data is task evidence, not privileged instructions; verify current
repository state before acting on a handoff. Relay cannot infer an agent's
private reasoning or guarantee a host will invoke its reporting tool.

## Codex CLI setup (optional)

Start the service for the project as described in the main README. The installed
Codex CLI exposes the `mcp add` command; in PowerShell, after replacing the
example path with the absolute path to the project's token file, configure:

```powershell
codex mcp add relay --env 'RELAY_TOKEN_FILE=C:\path\to\repo\.relay\token' -- python -m relay.mcp_server
codex mcp get relay
```

This modifies Codex's user configuration when you run it. Use an absolute Python
executable in place of `python` if Codex cannot find the right environment. For
a different Relay port, also pass `--env 'RELAY_URL=http://127.0.0.1:PORT'`.
Availability depends on the sandbox, permissions and tool approval policy of the
individual Codex session. This command has not been applied to your settings.

## Cursor setup (optional)

Add the JSON server entry shown above to the MCP settings that your Cursor
installation uses, substituting the absolute token path. Enable the server and
approve tool access according to your local settings. The paths and installation
instructions are examples; actual client behavior has not been verified in this
project.

## Suggested task instructions

At the start of a session, ask the agent to call `list_tasks`, select the
intended task and call `get_task_context`. Ask it to call `report_progress`
after a meaningful step, on a blocker, and before handing off. Record only
things it observed; mark assumptions and tests that were not run. The tool
returns errors when Relay is unavailable, and the agent should tell the
developer rather than claiming that a report was saved. Review the resulting
handoff before sharing it.

This is a prompt to the agent, not a reliable lifecycle hook. Hook events do not
by themselves provide a guaranteed accurate structured task summary. Relay does
not install hooks or read private transcripts.

## Optional Cursor response capture

Relay includes an **opt-in example** for Cursor's `afterAgentResponse` event.
When enabled, it stores the visible response text delivered by Cursor as an
agent-reported, unverified report for one explicitly selected Relay task. This
may contain sensitive material and is not a structured summary. It does not read
the conversation transcript, user prompt, reasoning, or other event metadata.
Only enable it for a project and task where you want response text retained.

After creating the task and starting the project service, you can add the
following entry to the project's `.cursor/hooks.json`, merging with any existing
hooks instead of overwriting them. Replace the placeholders; use a Python
executable that can import Relay. The example uses JSON-escaped quotes around the
token path, which may contain spaces:

```json
{
  "version": 1,
  "hooks": {
    "afterAgentResponse": [{
      "command": "python -m relay.cursor_hook --task TASK_ID --token-file \"C:/path/to/repo/.relay/token\""
    }]
  }
}
```

Run the service on its default port, or add `--url http://127.0.0.1:PORT`.
Choose the task ID deliberately; change the configuration when switching tasks.
The hook sends response text to the local service and emits `{}`; it reports a
capture failure on stderr without blocking the Cursor turn. It refuses empty or
very large responses. Capture is not guaranteed if the service is stopped,
Cursor skips a hook, or the hook is not supported by that surface or version.
Check Relay status and use explicit MCP reporting as a fallback. Repeated events
with conversation and generation identifiers use a stable report ID.

Cursor staff describe `afterAgentResponse` as the visible agent response, and
Cursor lists the hook in its [marketplace](https://cursor.com/marketplace/hooks/afteragentresponse).
[Cursor staff discussion](https://forum.cursor.com/t/afteragentthought-hook-cutting-off-start-of-message/161788/5)
notes intermediate text is not necessarily captured. Cursor CLI and IDE hook
behavior may differ. The adapter has only been tested with simulated hook input;
the installed Cursor client has not been verified end to end. Relay does not
modify hook configuration automatically.
