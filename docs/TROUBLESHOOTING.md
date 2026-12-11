# Troubleshooting Relay

| Symptom | What to check |
| --- | --- |
| `relay` is not recognized | Activate the same environment used to install Relay. With Windows PowerShell activation blocked, invoke `.\.venv\Scripts\relay.exe` directly from the source directory and give it `--repo "PROJECT_PATH"` before the command. |
| Install can’t find `relate-db` | Confirm Python 3.10+ and a compatible wheel for your OS and architecture. Ensure pip can reach the package index and rerun `python -m pip install .` from the Relay checkout. Windows was verified; this submission did not verify macOS/Linux. |
| Relay can’t identify a Git repository | Check that you are inside the intended Git repository or use `relay --repo "PROJECT_PATH" status`. For the demo fixture, change to the absolute `project` path that the example script prints. |
| The dashboard opens but shows no activity | Select the intended task. Run `relay status`. If necessary create a task from the dashboard or with `relay start "Describe the task"`. |
| A configured agent is not listed as connected | Run `relay doctor`, reopen the agent in the same Git project, and enable its project MCP entry where the host asks. A saved config is not a connection. A conflicting existing config is not overwritten. Fall back to `relay context` and `relay report --file report.json` while diagnosing. |
| “Port is serving a different project” | Don’t stop the other project. Choose a different available loopback port, then use the same override before each command, for example `relay --port 38621 status` and `relay --port 38621 dashboard`. A custom MCP config must point at the same local port. |
| A report or graph edge is missing | Check project and task, inspect `relay timeline --limit 10`, and review the retrieval policy and any review decisions. Ordinary prose does not automatically become a relationship. Use a structured report for explicit knowledge. |
| A handoff warns Git has changed | The workspace no longer matches the saved observation. Check the current Git diff and tests. Make a fresh handoff when the work is ready rather than treating saved context as current truth. |

Stopping the service does not erase the database. Avoid removing `.relay` or opening its live database files separately while Relay is running.
