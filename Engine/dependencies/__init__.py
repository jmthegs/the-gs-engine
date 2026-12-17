"""Upstream dependencies, approvals and staleness.

Node keys: log:S12 (or log:S12#Beat), prep:S12, prose:S12, state:S12, outline:S12, file:<path>.
Approving or recording a node stores its own hash and the hash of everything upstream of it.
A node is potentially stale when any of those upstream hashes no longer match.
"""
from __future__ import annotations

import re
import time

from core import (CANON_KINDS, CONVENTIONS, OUTLINE, PREMISE, RULES, STORYLINE, THEMES, THIRD_RAIL,
                  Refused, content, doc_sha, kind_of, parse_log, scene_id, sha)
from indexing import entity, files, locate, outline


def node_path(P, key: str) -> str:
    kind, _, ref = key.partition(":")
    ref = ref.split("#")[0]
    if kind == "file":
        return ref
    if kind == "outline":
        return OUTLINE
    return outline.scene_path(P, ref, "log" if kind == "state" else kind)


def node_sha(P, key: str) -> str | None:
    """Current hash of a node, or None when it does not exist or has no content yet."""
    kind, _, ref = key.partition(":")
    ref, _, head = ref.partition("#")
    if kind == "outline":
        try:
            return outline.entry_sha(outline.scene(P, ref))
        except Refused:
            return None
    if kind == "state":
        from memory import states
        return states.scene_sha(P, ref)
    try:
        text = P.text(node_path(P, key))
    except Refused:
        return None
    if text is None or not content(text):
        return None
    if kind == "log" and head:
        beat = parse_log(text)["beats"].get(head)
        return sha(beat) if beat else None
    return doc_sha(text)


def ref_paths(P, refs) -> tuple[list[str], list[str]]:
    """Resolve author-written references to files. Returns (paths, unresolved)."""
    good, bad = [], []
    for r in refs:
        try:
            good.append(locate(P, r)[0])
        except Refused:
            bad.append(r)
    return good, bad


def _owner(P, rel: str) -> str:
    from indexing import entities
    return next((e["id"] for e in entities(P) if e["path"] == rel), "")


def upstream(P, key: str) -> list[str]:
    """Authoritative sources a node rests on (only those that currently have content)."""
    kind, _, ref = key.partition(":")
    ups: list[str] = []

    def add(rel):
        if rel:
            ups.append(f"file:{rel}")

    def add_entity(name, kind):
        e = entity(P, name, kind) if name else None
        add(e and e["path"])

    if kind in ("log", "prose"):
        s = outline.scene(P, ref)
        pov = entity(P, s["pov"], "character") if s["pov"] else None
        if kind == "log":
            ups.append(f"outline:{s['id']}")
            before = None
            if s["status"].lower() != "cut":
                before = outline.neighbours(P, s["id"])["prev_pov"]
            if before:
                ups.append(f"log:{before['id']}#Realization")
            add(THIRD_RAIL), add(RULES)
            for c in [s["pov"], *s["cast"]]:
                add_entity(c, "character")
            if pov:
                add_entity(pov["id"], "arc")
            for t in s["threads"]:
                add_entity(t, "thread")
        else:
            ups += [f"log:{s['id']}", f"prep:{s['id']}"]
            add(CONVENTIONS)
            if pov:
                add_entity(pov["id"], "voice")
        add_entity(s["location"], "world")
        for rel in ref_paths(P, s["canon"])[0]:
            add(rel)
    elif kind == "state":
        ups.append(f"log:{ref}")
    elif kind == "file":
        k = kind_of(ref)
        if k == "foundation" and ref != PREMISE:
            add(PREMISE)
        elif k == "character":
            add(THIRD_RAIL)
        elif k == "storyline":
            add(PREMISE), add(THIRD_RAIL), add(THEMES)
        elif k == "arc":
            add(STORYLINE), add_entity(_owner(P, ref), "character")
        elif k == "thread":
            add(STORYLINE)
        elif k == "voice":
            add_entity(_owner(P, ref), "character")
        elif k == "outline":
            add(STORYLINE)
            ups += [f"file:{a}" for a in files(P, "arc")]
    ups = [u for u in dict.fromkeys(ups) if u != key]
    return [u for u in ups if node_sha(P, u)]


def status(P, key: str) -> str:
    """missing | empty | draft | approved | changed   (prose: missing | unrecorded | recorded | edited | final)"""
    now, e = node_sha(P, key), P.ledger["entries"].get(key)
    prose = key.startswith("prose:")
    if now is None:
        try:
            return "empty" if P.text(node_path(P, key)) else "missing"
        except Refused:
            return "missing"
    if not e:
        return "unrecorded" if prose else "draft"
    if e["sha"] != now:
        return "edited" if prose else "changed"
    if prose:
        return "final" if e.get("final") else "recorded"
    return "approved"


def file_status(P, rel: str) -> str:
    """Status of any document by path, for labelling retrieved material."""
    k = kind_of(rel)
    m = re.search(r"/(S\d+)\b", rel)
    if k in ("log", "prose", "prep") and m:
        return status(P, f"{k}:{m.group(1)}")
    if k in CANON_KINDS:
        return status(P, f"file:{rel}")
    if k == "proposal":
        return "PROPOSAL - not canon"
    return ""


def record(P, key: str, note: str, final: bool = False) -> dict:
    now = node_sha(P, key)
    if now is None:
        raise Refused(f"{node_path(P, key)} is missing or empty")
    e = {"sha": now, "date": time.strftime("%Y-%m-%d"), "note": note,
         "upstream": {u: node_sha(P, u) for u in upstream(P, key)}}
    if final:
        e["final"] = True
    P.ledger["entries"][key] = e
    return e


def stale(P) -> dict:
    """Direct staleness (an upstream source changed) and what sits further downstream of it."""
    entries, direct = P.ledger["entries"], {}
    for key, e in entries.items():
        if node_sha(P, key) is None:
            continue
        now = {u: node_sha(P, u) for u in upstream(P, key)}
        why = [u for u, h in now.items() if e["upstream"].get(u) != h]
        why += [u for u in e["upstream"] if u not in now]
        if why:
            direct[key] = sorted(why)
    indirect, frontier = {}, set(direct)
    while frontier:
        nxt = set()
        for key, e in entries.items():
            if key in direct or key in indirect:
                continue
            via = sorted({u.split("#")[0] for u in e["upstream"]} & frontier)
            if via:
                indirect[key] = via
                nxt.add(key)
        frontier = nxt
    P.metric["stale"] = len(direct)
    return {"direct": direct, "indirect": indirect}


def scene_order_issues(P) -> list[dict]:
    """Deterministic checks of declared scene dependencies."""
    out, ss = [], outline.scenes(P)
    ids = {s["id"]: s for s in ss}
    cut = {s["id"] for s in outline.scenes(P, True)} - set(ids)
    for s in ss:
        for f in s["follows"]:
            if f not in ids:
                why = "is cut" if f in cut else "does not exist"
                out.append(dict(level="error", where=s["id"], msg=f"Follows {f}, which {why}"))
            elif ids[f]["pos"] >= s["pos"]:
                out.append(dict(level="error", where=s["id"],
                                msg=f"Follows {f}, which comes later in the outline"))
    return out


def approve(P, ref: str, note: str) -> list[str]:
    """Record the author's approval of a Logic Log (with its preparation) or a canon document."""
    from validation import check_log
    if re.fullmatch(r"[sS]?\d+", ref):
        sid = scene_id(ref)
        errors = [f for f in check_log(P, sid) if f["level"] == "error"]
        if errors:
            raise Refused(f"{sid} Logic Log cannot be approved: " + "; ".join(f["msg"] for f in errors))
        done = [f"log:{sid}"]
        if node_sha(P, f"prep:{sid}"):
            done.append(f"prep:{sid}")
    else:
        rel = locate(P, ref)[0]
        if kind_of(rel) not in CANON_KINDS:
            raise Refused(f"{rel} is not an approvable document")
        done = [f"file:{rel}"]
    for k in done:
        record(P, k, note)
    P.save_ledger()
    return done


def record_prose(P, sid: str, note: str, final: bool) -> list[str]:
    sid = scene_id(sid)
    if status(P, f"log:{sid}") != "approved":
        raise Refused(f"{sid} Logic Log is {status(P, f'log:{sid}')}; prose cannot be recorded against it")
    if P.text(outline.scene_path(P, sid, "prose")) is None:
        raise Refused(f"{sid} has no manuscript")
    record(P, f"prose:{sid}", note, final)
    P.save_ledger()
    return [f"prose:{sid}"]
