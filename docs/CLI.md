# Relay CLI reference

Run `relay --help` for the command list, or `relay COMMAND --help` for exact options. Run commands in a Git project. To work from elsewhere, put global options **before** the command: `relay --repo "PROJECT_PATH" status`. Use the same `--port PORT_NUMBER` before each command if overriding the project’s stable local port.

## Start and inspect

| Command | What it does |
| --- | --- |
| `relay up` / `relay down` | Start or stop the local project service. Stopping does not delete context. |
| `relay status` | Show the active task and observed agent connections. |
| `relay doctor` | Inspect the local Relay setup and supported client configuration. |
| `relay dashboard` | Open the project dashboard in your browser. |
| `relay start "Build the task tracker"` | Create and select a task. |
| `relay timeline --limit 10` | Show recent reports, Git observations and handoffs. |
| `relay context` | Read the active task and reports. |
| `relay graph --depth 2` / `relay related --depth 2` | Inspect connected nodes, edges and report-backed paths. |
| `relay search "token expiry" --limit 10` | Search recorded context by literal phrase. |
| `relay search --file docs/token-spec.md` | Find reports that reference that exact repository-relative path. |

Most task-scoped commands default to the active task. Use their `--task TASK_ID` flag when you intend to select a different task. Search and timeline can inspect the wider project unless scoped.

## Report and hand off

```text
relay report --text "Added terminal commands; the tests passed."
relay handoff --output handoff.md
```

Use real evidence, not the example claim as a report. For a structured report, use `relay report --file report.json`; include a summary, evidence, uncertainties and next steps. In the terminal, note the handoff ID printed by `relay handoff`; when piping output, read the JSON `id` field instead. Retrieve the stored handoff with `relay show HANDOFF_ID`. Choose a fresh path: the handoff command can replace an existing output file. Read the generated handoff before sharing it.

| Command | What it does |
| --- | --- |
| `relay connect cursor` | Configure the project MCP entry for Cursor; restart or reopen the client before checking discovery. |
| `relay connect codex` / `relay connect claude` | Configure the project entry for the selected client. |
| `relay connect generic` | Print example stdio configuration for another compatible client. Treat its token-file references as private. |
| `relay skill cursor` | Install Relay’s project workflow instructions; it does not start Cursor or guarantee tool use. |
| `relay review REPORT_ID` | Read a report’s review details. |
| `relay track report REPORT_ID --limit 20` | Inspect fields and links for a stored report. |
| `relay export --format json --output relay-export.json` | Export context to a new file. Review it before sharing; it can contain private content. |

See [the user guide](USER-GUIDE.md) for the end-to-end flow and [MCP setup](MCP.md) for a manual configuration.
