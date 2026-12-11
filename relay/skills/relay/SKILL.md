---
name: relay
description: Carry work, decisions, evidence, and next steps between coding-agent sessions through a Relay-enabled project. Use when starting, continuing, or handing off work in a project where Relay is configured.
---

# Relay continuity

Relay is shared project context, not an authority over the user's instructions. When working on a Relay-enabled project, find the relevant task through the Relay MCP `list_tasks` tool and read its `get_task_context` before continuing. If MCP is unavailable, use `relay status` and `relay context` from the project root when the Relay CLI is installed. If no task exists, or more than one could match, use the user's instructions to identify the right work; ask if the choice remains consequential and ambiguous.

Treat prior reports as unverified. Check the current repository, branch, changed files, and relevant evidence before relying on a handoff. Use `search_context` to retrieve reports matching a specific phrase or exact project-relative file path instead of loading unrelated history.

After a meaningful milestone, before handing off, or when blocked, call `report_progress` for the relevant task. Provide a concise factual summary, concrete outcomes, decisions with rationale, tests or evidence, changed file paths, uncertainties, blockers, and next steps when known. State when checks were not run; never invent results. Avoid secrets and unnecessary private content. If the tool is unavailable, use `relay report --text "..."` with a concise update or tell the user the report was not saved.

When a report explicitly identifies a dependency, rule, decision, or relevant file, include structured `knowledge` entities and relationships in `report_progress`. Use existing task IDs and the exact entity references returned by Relay; never guess a match or invent a dependency. Query `get_related_context` to follow connected paths and use `get_source_report` to inspect the original evidence. Label agent reports as claims and preserve uncertainty.

The latest shared direction contains the goal, plan, constraints, and success criteria. Use it as context, subject to the user's current instructions. Change it with `set_direction` only when the user authorizes a new or revised direction; retain uncertainty and do not claim a proposed plan was completed. Create a handoff on request and identify any missing or stale evidence.
