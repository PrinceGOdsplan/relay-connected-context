# User guide

1. In your Git project, run `relay dashboard` and start a task.
2. Set its goal, plan and constraints under **Shared direction**.
3. Run `relay connect cursor` or `relay connect codex` and reopen the project in that client. See [MCP setup](MCP.md).
4. Record a milestone with `report_progress`, **Add update**, or `relay report --file report.json`.
5. Choose **Create handoff**. In the next session, open the same project and call `get_task_context` or paste the reviewed handoff.
6. Use **Show graph** and **View source report** to check the evidence.

`relay down` stops the local service without deleting the project’s store.
