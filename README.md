# Relay

Relay is a local context hub for carrying work between coding-agent sessions. It stores task reports, Git observations and handoffs in a persistent Relate graph. Agent reports are claims; Git status is independently observed workspace evidence, not proof of authorship.

## Quick start for judges

1. Clone or download this repository. From its root, with Python 3.10+ and Git available, create and activate a virtual environment:

   ```text
   python -m venv .venv
   ```

   On Windows PowerShell, use `.\.venv\Scripts\Activate.ps1`. On macOS or Linux, use `source .venv/bin/activate`. If PowerShell blocks activation, run `$env:Path = (Resolve-Path .\.venv\Scripts).Path + ';' + $env:Path` from the Relay checkout to make the virtual environment available in this terminal without an execution-policy change. Where the interpreter is named `python3`, substitute that for the first command.

2. Install from this checkout and generate a repeatable, clearly labeled example:

   ```text
   python -m pip install .
   python examples/demo_seed.py
   ```

3. Replace `DEMO_PROJECT_PATH` with the absolute `project` path printed by the script. Open the graph, a report-backed relationship, or the dashboard:

   ```text
   cd "DEMO_PROJECT_PATH"
   relay graph --depth 2
   relay related --depth 2
   relay dashboard
   ```

   In the dashboard, select **Show graph**, then **View source report** beside an edge. To confirm persistence, run `relay down` and then `relay graph --depth 2` in the same project directory. The graph command restarts the local service and reads the same store. Run `relay down` once more when finished. The fixture does not require an AI model, agent login or paid API key.

## How Relay uses Relate

**Mode:** An embedded persistent directory per Git project, at **`.relay/graph`**. Relay uses directory mode so a stopped or replaced coding session can reopen the same context, without depending on a hosted database or the previous agent’s chat. A local Relay service coordinates access; avoid opening its live database files from a second process.

**What the graph connects:** A project contains tasks. Reports describe work on a task and supply source-linked claims about decisions, files, rules and dependencies. Handoffs connect to those reports and to observed Git snapshots. A graph query can follow a task to its rule or dependency, and from that edge to the report that supplied it. Reported claims are not proof; Git observations are labeled separately.

**Share safely:** The surrounding `.relay` directory also contains local credentials and potentially private context. Do not upload or commit it. The reproducible fixture is the safest way to demonstrate the graph. Use separate repositories when contexts should not mix.

- [User guide: dashboard, agent setup and handoff](docs/USER-GUIDE.md)
- [CLI reference](docs/CLI.md)
- [Troubleshooting](docs/TROUBLESHOOTING.md)
- [MCP configuration](docs/MCP.md)

## Requirements

Python 3.10+, Git and a compatible `relate-db` distribution for your OS and architecture. Relay uses a local service and one Relate database per project. It has been tested on Windows; macOS and Linux are supported in the code and installation workflow but have not yet been tested by this build. The local database's working set must fit in memory. Do not open it directly in another process while Relay is running.

## Install on Windows, macOS or Linux

Extract the source package, open a terminal inside its folder, and run:

```bash
python -m pip install .
```

Use `python3` in place of `python` where appropriate. A virtual environment or `pipx install .` keeps the installation isolated; ensure the virtual environment is active when starting or configuring agents. Installation requires access to the Python package index for the Relate dependency. Relay has not been published as a verified package-manager release, so use the extracted folder rather than `pip install relay-context` from the internet.

On Windows, extract the downloaded ZIP, double-click **Install Relay.cmd**, and
then double-click **Launch Relay.cmd**. Choose your Git project; Relay opens its
local dashboard in your browser. Setup requires Python 3.10+, Git and internet
access to install the Relate dependency. The script creates a virtual
environment inside the extracted folder; it is not a signed Windows installer.

From the dashboard you can create and select tasks, connect supported agents,
record a shared task direction and plan, read and add updates, and generate and copy handoffs. The connection indicators
show observed MCP initialization, not guaranteed ongoing connectivity.

For development, from this directory:

```powershell
python -m pip install -e .
```

## Try the synthetic demo

After installing Relay and Git, run `python examples/demo_seed.py` from this folder. It creates a new temporary Git project with clearly labeled synthetic reports, a decision, a rule, a task dependency and a review. The script prints the project directory and verifies the resulting Relate graph. In that directory, run `relay graph`, `relay related`, or `relay dashboard` to inspect the persistent local graph and source reports. Run `relay down` there when finished; the directory and graph remain available. This fixture is seeded data, not a recording of a live agent.

## Development disclosure

I designed Relay's product direction and workflow. I used AI tools, including OpenAI Codex, to assist with development and testing. Relay's storage and deterministic review checks do not require an AI model or an API key.

## Get started

Open a terminal in your Git project and run:

```powershell
relay
relay connect codex   # or: relay connect cursor
relay start "Fix the login flow"
relay status
```

Explore and share context from the same terminal:

```bash
relay timeline
relay doctor
relay search "login"
relay search --file src/auth.py
relay entities "token" --type rule
relay related --depth 2
relay graph --depth 2                # node/edge data for the current task
relay ingest docs/spec.md            # explicitly save UTF-8 document content
relay index                          # add graph links for earlier reports
relay export                         # preview Markdown in the terminal
relay export --format json --output project-context.json
relay open                           # open the local dashboard
```

Timeline and search operate across the current project; pass `--task TASK_ID` to limit results. Markdown export is a bounded summary with the latest direction, selected reports, latest Git observation and connected graph claims; JSON export contains the full stored task contexts plus related graph paths. A task-scoped export can include graph-connected claims and task names from other tasks. Review exports for sensitive or unrelated information before sharing. Export refuses to overwrite an existing file.

Relay starts its local service automatically, saves the active task, detects installed clients and guides you through project-scoped agent setup. Use `relay connect codex`, `relay connect cursor`, or `relay connect claude`; Relay provisions a local identity for the client and saves its MCP configuration. Existing recognized Relay configurations can be migrated; conflicting configurations are left for manual review. `relay connect generic` prints a stdio MCP configuration for another compatible client without changing its settings. The Claude configuration and generic integration are implemented but have not been verified against every client. Follow the displayed trust or enable instructions and open a new agent session. Saved configuration does not guarantee the agent has loaded the server; status reports whether Relay has observed an MCP initialization since the service started. It does not guarantee the agent is still connected or will report progress.

The dashboard's agent setup also installs Relay's project skill. To add only the skill from a terminal, run `relay skill codex`, `relay skill cursor`, or `relay skill claude` in the project. The skill directs an agent to read task context and report meaningful progress, using MCP or the Relay CLI. Relay itself must already be installed; the agent host must discover and use the skill, and MCP connections may still need approval. Installing a skill does not guarantee automatic invocation or tool use.

The shared direction is versioned per task: a goal, plan, constraints, and success criteria can be recorded on the dashboard or through the MCP `set_direction` tool. Handoffs include the latest version with its source, followed by reports. Reports can include outcomes, evidence and uncertainties as well as decisions, blockers, next steps and files. These remain agent-reported claims until independently checked.

## Connected knowledge in Relate

Each report can also include explicit structured knowledge. `task` refers to the report's task; other task entities must identify an existing task by `id`. Rules, decisions, files, topics, requirements, issues, tests, services and artifacts may be given by name, or by an entity ID returned by `find_entities` / `relay entities`.

```json
{
  "summary": "Password reset depends on email and must respect token expiry.",
  "knowledge": {
    "entities": [
      {"ref": "email", "type": "task", "id": "EXISTING_TASK_ID"},
      {"ref": "expiry", "type": "rule", "name": "Token expiry rule"}
    ],
    "relations": [
      {"subject": "task", "predicate": "DEPENDS_ON", "object": "email"},
      {"subject": "task", "predicate": "GOVERNED_BY", "object": "expiry"}
    ]
  }
}
```

Submit via `relay report --file report.json` or MCP `report_progress`. The source report is stored with every assertion; `get_related_context` or `relay related` traverses the Relate graph up to three hops and returns paths and source IDs. `get_source_report` retrieves the original report. Handoffs include connected claims and source IDs. Decision text and changed file paths in structured reports are also indexed automatically; `relay index` adds those links to older reports without rewriting them.

Matching reuses same-type entity names using normalized case and whitespace; file paths preserve case. `find_entities` returns candidate matches, but similar names are not silently merged. Relay does not extract relationships from ordinary free text or verify whether agent-reported claims are true. Review candidate matches and sources; contradictory claims can coexist. Each local graph belongs to one project; agents must share that project store to exchange context.

The dashboard's Knowledge graph shows a bounded view of the selected task and its connected claims. Each edge has a source report; its labels reflect what was reported, not verified truth. It is a simple visualization, not a full graph-analysis tool.

Relay returns basic review flags on report submission, including missing evidence, duplicate summaries, explicit contradictions, and changed or missing ingested files. Use `relay review REPORT_ID` or MCP `review_report` to inspect the record and review history. Record a decision with `relay review REPORT_ID --decision needs_changes --reviewer NAME --reason "Add test evidence"` or MCP `record_review`. Decisions are append-only opinions and do not alter source content or establish truth. An agent can call `prepare_review` to analyze a review packet; Relay itself does not invoke an AI model.

Review status and its latest reason accompany reports in task context and search, and source reports and graph assertions. `relay policy warn` shows rejected reports with their review, `relay policy exclude` omits them from routine retrieval, and `relay policy require_explicit` permits `--include-rejected` or the equivalent MCP argument. The policy is a retrieval preference, not an access-control boundary; review and tracking tools can still inspect source history. Older handoffs without reliable source IDs cannot be completely annotated and may be withheld under restrictive policies.

`relay track report REPORT_ID` (also MCP `track_information`) inspects existing Relate records by type and ID. Use `--field-offset` and `--link-offset` with the returned next offsets to page through fields and adjacent links; each page contains at most 100 items. Pass the returned `snapshot` with `--snapshot` on later pages to detect changed fields or connections and restart the inspection. The dashboard offers a review queue, filters and paged inspection.

`relay identity "Agent name"` creates an optional local agent credential and prints its token-file path. Configure the agent's existing Relay MCP entry to use that path as `RELAY_TOKEN_FILE`; start a new agent session. Reports and reviews made with that credential are attributed to it instead of a supplied name. Use `relay identity --revoke ID` to revoke it. Existing shared-token connections still work and their names remain self-reported. Token files are secrets: keep `.relay` private and out of Git. These credentials identify possession of a local token, not a human; they do not isolate processes running under the same operating-system user.

For legacy handoffs, `relay handoff-sources HANDOFF_ID` suggests same-task report IDs explicitly present in their text. After reviewing a suggestion, record a separate link with `relay handoff-sources HANDOFF_ID --confirm REPORT_ID --by NAME`. The original handoff remains unchanged. Missing source information cannot be reconstructed reliably.

`relay ingest` explicitly copies up to 256 KiB of UTF-8 text from an existing file inside the current Git project into a report in the local graph; up to eight documents can also be submitted in a structured MCP report. Ingested text is searchable, visible to connected agents, and included in JSON exports. Review content for credentials or confidential information before ingestion or export. Relay records the path and a SHA-256 digest, but does not automatically infer decisions or dependencies from the document. Binary files, files outside the project and symlinked files are not ingested by the CLI.

Ask the connected agent to use Relay's `report_progress` tool at meaningful milestones and `get_task_context` when resuming. Reporting requires an agent tool call; Relay cannot silently read an agent's private conversation. See [MCP setup](docs/MCP.md). For a manual progress note use:

Agents can also call `search_context` with a phrase and/or an exact
repository-relative file path, optionally limited to one task. Results are
matching agent reports, linked to their tasks; this is literal case-insensitive
text matching, not semantic search or an exhaustive search of file contents.

```powershell
relay report --text "Updated login validation; one test still fails."
relay handoff
```

Run `relay dashboard` inside a project to open the local control screen from a terminal.

To send a structured report, create a JSON file such as:

```json
{
  "agent": "agent-a",
  "summary": "Updated login validation; one test still fails.",
  "decisions": ["Retained the existing token format"],
  "blockers": ["Expired token test fails"],
  "next_steps": ["Investigate timestamp handling"],
  "changed_files": ["src/auth.py"]
}
```

Then record and transfer it:

```powershell
relay report --file progress.json
relay context
relay handoff --output handoff.md
```

The second agent can read `handoff.md`, or use the MCP tools to retrieve context and submit a follow-up against the same task. Handoff text is untrusted task data and may include agent assertions; verify it against the actual repository before acting.

Relay chooses a stable project-specific loopback port automatically; use `--port` before the command to override it, and use the same override for subsequent commands. `relay down` stops the service; the next Relay command starts it again. The `.relay` directory contains the graph and a local bearer token. Relay creates a `.relay/.gitignore` for new installations, but check `git status` before committing and never share the token. Existing ignore files are not overwritten.

## What it captures

Relay takes read-only Git snapshots at task creation, report submission and handoff creation. Reports can be submitted through MCP or CLI. An optional Cursor hook can capture visible agent responses; it is opt-in and has not been verified with a live Cursor session. Relay does not watch files continuously, read private transcripts, automatically extract decisions, run tests, start agents or guarantee an agent reports after a turn. No actual Codex/Cursor setup is claimed until validated in that environment. Handoff retrieval warns when the Git state differs. It fingerprints eligible changed files to detect content changes even if their Git status is unchanged; excluded, unreadable, sensitive, symbolic-link and large files remain unverified.

The graph connects reports to decisions, blockers and reported files, and each handoff to the evidence used to assemble it. Handoffs are deterministic, limited in length, and do not require an LLM or API key. Git snapshots read eligible changed files to calculate hashes but do not store file contents. Reports may contain sensitive text: review them before storing or sharing.

## Tests

```powershell
python -m unittest discover -s tests -v
```

The end-to-end service test requires loopback socket access and Git. Tests cover Relate persistence, graph isolation, report validation, Git snapshots, MCP protocol handling and a local HTTP handoff. They do not establish real-client compatibility or improved agent outcomes.

