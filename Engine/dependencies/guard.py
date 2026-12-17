"""PreToolUse hook: snapshots authoritative files and blocks prose that has no approved Logic Log.

Silent when a write is fine, so it costs no tokens in normal use."""
from __future__ import annotations

import json
import re
import sys

from core import LEDGER, Refused, frontmatter, kind_of
from dependencies import status
from indexing import refresh


def _decide(decision: str, reason: str):
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse", "permissionDecision": decision,
        "permissionDecisionReason": reason}}))


def evaluate(P, tool: str, file_path: str) -> tuple[str, str] | None:
    """Return (decision, reason), or None to let the write proceed normally."""
    try:
        rel = P.rel(file_path)
    except Refused:
        return None
    if rel.lower() == LEDGER.lower():
        return "deny", "The approval ledger is written only by: python Engine approve / record."
    kind = kind_of(rel)
    if not kind:
        return None
    refresh(P)
    P.snapshot(rel)
    exists, whole = P.path(rel).is_file(), tool == "Write"
    if kind == "prose":
        m = re.match(r"(S\d+)\b", rel.rsplit("/", 1)[-1])
        if not m:
            return "deny", "Manuscript files must be named 'S## - Title.md' to match their Logic Log."
        sid = m.group(1)
        log = status(P, f"log:{sid}")
        # Small edits to existing prose stay possible while its log is being revised.
        if log != "approved" and (whole or not exists or log != "changed"):
            return "deny", (f"{sid} Logic Log is {log}. Prose requires an approved Logic Log: "
                            "resolve it upstream and get the author's approval first.")
        if exists and whole and status(P, f"prose:{sid}") == "final":
            return "ask", f"{sid} manuscript is marked final. Replace the whole file?"
    elif exists and whole:
        m = re.match(r"(S\d+)\b", rel.rsplit("/", 1)[-1])
        key = f"log:{m.group(1)}" if kind == "log" and m else f"file:{rel}"
        if key in P.ledger["entries"]:
            return "ask", f"{rel} has author approval. Replace the whole file?"
        if kind == "proposal" and frontmatter(P.text(rel) or "")[0].get("status") != "pending":
            return "ask", f"{rel} is already decided. Replace it?"
    return None


def run(P) -> int:
    data = json.load(sys.stdin)
    verdict = evaluate(P, data.get("tool_name", ""), (data.get("tool_input") or {}).get("file_path", ""))
    if verdict:
        _decide(*verdict)
    return 0


def history(P, rel: str) -> list[str]:
    folder = P.root / ".snapshots" / rel
    return [p.name for p in sorted(folder.glob("*.md"), reverse=True)] if folder.is_dir() else []


def restore(P, rel: str, name: str):
    if name not in history(P, rel):
        raise Refused(f"No snapshot '{name}' for {rel}")
    P.write(rel, (P.root / ".snapshots" / rel / name).read_text("utf-8-sig").replace("\r\n", "\n"))
