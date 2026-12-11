# CLI reference

```sh
relay --help
relay graph --help
relay --repo "PROJECT_PATH" status
```

Global flags `--repo` and `--port` go before the command.

| Task | Command |
| --- | --- |
| Start or stop the service | `relay up` / `relay down` |
| Open the dashboard | `relay dashboard` |
| Check project or agent setup | `relay status` / `relay doctor` |
| Create a task | `relay start "Build the task tracker"` |
| Read task context or activity | `relay context` / `relay timeline --limit 10` |
| Inspect graph or paths | `relay graph --depth 2` / `relay related --depth 2` |
| Search by phrase or file | `relay search "token expiry"` / `relay search --file docs/token-spec.md` |
| Record an update | `relay report --file report.json` |
| Save a handoff | `relay handoff --output handoff.md` |
| Reopen a handoff | `relay show HANDOFF_ID` |
| Set up a client | `relay connect cursor` / `relay connect codex` / `relay connect claude` |
| Inspect a report | `relay review REPORT_ID` / `relay track report REPORT_ID --limit 20` |
| Export JSON | `relay export --format json --output relay-export.json` |

## Record and pass on a milestone

```sh
relay report --text "Task storage is ready. Next: add the CLI."
relay handoff --output handoff.md
```

The handoff includes the active task, recorded reports, related evidence, and observed Git state. Use `--task TASK_ID` where supported. Choose a new handoff filename to avoid overwriting. When piping handoff output, read its JSON `id` field.
