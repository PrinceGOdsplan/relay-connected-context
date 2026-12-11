"""Read-only Git observations for a Relay task.

Git state is workspace evidence, not evidence of which person or agent made an edit.
"""
from __future__ import annotations

import subprocess
import hashlib
from pathlib import Path


def _git(root: Path, *args: str, allow_failure: bool = False) -> str:
    result = subprocess.run(
        ["git", "-C", str(root), *args], capture_output=True, text=True,
        encoding="utf-8", errors="replace", check=False,
    )
    if result.returncode and not allow_failure:
        raise ValueError(f"Git {' '.join(args)} failed: {result.stderr.strip()}")
    return result.stdout.rstrip("\r\n") if result.returncode == 0 else ""


def snapshot(repo: str | Path) -> dict:
    """Return a read-only snapshot, including untracked paths but no file contents."""
    root = Path(repo).resolve()
    root = Path(_git(root, "rev-parse", "--show-toplevel")).resolve()
    branch = _git(root, "branch", "--show-current") or "(detached)"
    commit = _git(root, "rev-parse", "--verify", "HEAD", allow_failure=True) or None
    # -z avoids quoting and is safe for filenames with whitespace and newlines.
    raw = _git(root, "status", "--porcelain=v1", "-z", "--untracked-files=all")
    records = raw.split("\0") if raw else []
    changes = []
    i = 0
    while i < len(records):
        record = records[i]
        i += 1
        if not record:
            continue
        status, path = record[:2], record[3:]
        item = {"status": status, "path": path}
        if ("R" in status or "C" in status) and i < len(records):
            item["previous_path"] = records[i]
            i += 1
        if path == '.relay' or path.startswith('.relay/'):
            continue
        # Store a fingerprint, never file contents. Avoid following symlinks or
        # reading exceptionally large files, and report uncertainty explicitly.
        file_path = root / path
        try:
            name = file_path.name.lower()
            if name == '.env' or name.startswith('.env.') or file_path.suffix.lower() in {'.key', '.pem', '.p12', '.pfx'}:
                item["fingerprint_unavailable"] = "sensitive filename"
            elif file_path.is_symlink() or not file_path.resolve().is_relative_to(root):
                item["fingerprint_unavailable"] = "symlink"
            elif file_path.is_file():
                if file_path.stat().st_size > 8 * 1024 * 1024:
                    item["fingerprint_unavailable"] = "file exceeds 8 MiB"
                else:
                    item["sha256"] = hashlib.sha256(file_path.read_bytes()).hexdigest()
            else:
                item["fingerprint_unavailable"] = "missing or not a regular file"
        except OSError:
            item["fingerprint_unavailable"] = "unreadable"
        changes.append(item)
    changes.sort(key=lambda x: (x["path"], x["status"]))
    return {"repo_root": str(root), "branch": branch, "commit": commit,
            "dirty": bool(changes), "changes": changes,
            "source": "git", "attribution": "workspace"}


def compare_snapshots(before: dict, after: dict) -> list[str]:
    """Describe observable changes; unchanged dirty paths may still contain new edits."""
    warnings = []
    if before.get("repo_root") != after.get("repo_root"):
        warnings.append("Repository root differs from the handoff snapshot.")
    if before.get("branch") != after.get("branch"):
        warnings.append("Branch changed since the handoff.")
    if before.get("commit") != after.get("commit"):
        warnings.append("Commit changed since the handoff.")
    def path_status(changes):
        return [(x.get("path"), x.get("status"), x.get("previous_path")) for x in changes]
    if path_status(before.get("changes", [])) != path_status(after.get("changes", [])):
        warnings.append("Working-tree paths or statuses changed since the handoff.")
    old_hashes = {x['path']: x.get('sha256') for x in before.get('changes', [])}
    new_hashes = {x['path']: x.get('sha256') for x in after.get('changes', [])}
    if any(old_hashes[p] is not None and new_hashes.get(p) is not None and old_hashes[p] != new_hashes[p] for p in old_hashes):
        warnings.append("Dirty file contents changed since the handoff.")
    if before.get("dirty") or after.get("dirty"):
        warnings.append("Dirty file contents may have changed even if Git statuses match; verify them before continuing.")
    return warnings
