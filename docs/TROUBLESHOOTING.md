# Troubleshooting

| Problem | Try |
| --- | --- |
| `relay` not found | Activate the environment used to install it. See [Install and try](../README.md#install-and-try). |
| `relate-db` won’t install | Check Python version, platform wheel and access to your package index. |
| Wrong project | Use `relay --repo "PROJECT_PATH" status`. |
| Agent not initialized | Check `relay doctor`, reopen the project, and enable its MCP server in the client. |
| Port conflict | Use an available `--port` consistently in Relay commands and client configuration. |
| Missing report or edge | Check the selected task, review status and `relay timeline`. |
| Handoff reports changed Git state | Review the current diff and create a new handoff. |
