# Relay user guide

Relay keeps working context for one Git project. It does not run your agents, replace your chat app, or quietly collect their transcripts. You decide what to record.

1. **Start in your project.** Run `relay dashboard` in the Git repository. Create a task with a clear outcome, such as “Build the task-tracker CLI.” From a terminal, the equivalent is `relay start "Build the task-tracker CLI"`.
2. **Give the task direction.** On the dashboard, add the goal, plan, constraints and success criteria under **Shared direction**. Use concrete constraints (“preserve the task-file format”) rather than a full transcript.
3. **Connect the agent or use the CLI.** Run `relay connect cursor` or `relay connect codex` from that repository. Reopen the project in the client and follow its project-trust or MCP enablement prompts. Run `relay status` and look for observed MCP initialization. That signal is not proof an agent used a tool during a model turn.
4. **Record a milestone.** Ask the connected client to use `report_progress`, or run `relay report --file report.json` from the terminal. Record what changed, what you actually tested, uncertainty, and the next useful step. Agent reports are claims. The recorded Git snapshot is observed workspace state, not proof of authorship.
5. **Hand over to the next session.** Create a handoff in the dashboard, or run `relay handoff --output handoff.md`. In the next session, open the same Git project and ask the client to call `get_task_context`, or give it the reviewed handoff text. Confirm the next session sees the intended project and task. Review recovered claims against source reports and Git before acting.
6. **Inspect and stop.** Use **Show graph** and **View source report** in the dashboard, or run `relay related --depth 2`. Use `relay down` if you want to stop the background service. Local context remains on disk.

**Windows desktop launcher:** Extract the downloaded source ZIP, double-click `Install Relay.cmd`, then `Launch Relay.cmd`. Choose the Git project. These scripts do not install a signed Windows app. For the repeatable sample project, use the [judge quick start](../README.md#quick-start-for-judges).

**Privacy:** Keep the app on loopback and do not share .relay credentials, agent configuration, raw reports, or graph exports that contain private content. Only ingest documents you want connected agents to be able to read.
