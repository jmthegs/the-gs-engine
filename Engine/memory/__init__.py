"""Persistent narrative memory: plot threads, timeline and proposals (see states.py for characters)."""
from __future__ import annotations

import re
import time

from core import Refused, content, frontmatter, safe_name, set_meta, subtree
from indexing import char_id, entities, entity, files, outline

MOVES = ("opens", "advances", "complicates", "resolves")
EVENTS = "Memory/Timeline/Events.md"


# --- plot threads ---------------------------------------------------------------------------

def movements(P, e: dict) -> list[tuple[str, str, str]]:
    body = subtree(P.text(e["path"]), "Movements") or ""
    return re.findall(r"^-\s+\[(S\d+)\]\s+(\w+):\s*(.*)$", body, re.M)


def threads(P, at: str | None = None) -> list[dict]:
    """Threads with status derived from movements in narrative order (optionally as of a scene)."""
    pos = {s["id"]: s["pos"] for s in outline.scenes(P)}
    limit = pos.get(outline.scene(P, at)["id"]) if at else None
    out = []
    for e in entities(P, "thread"):
        meta = frontmatter(P.text(e["path"]))[0]
        mv = sorted((m for m in movements(P, e) if m[0] in pos), key=lambda m: pos[m[0]])
        if limit:
            mv = [m for m in mv if pos[m[0]] < limit]
        st = "resolved" if mv and mv[-1][1] == "resolves" else "open" if mv else "planned"
        if meta.get("status", "").lower() == "abandoned":
            st = "abandoned"
        planned = [s["id"] for s in outline.scenes(P)
                   if any((entity(P, t, "thread") or {}).get("id") == e["id"] for t in s["threads"])]
        out.append(dict(id=e["id"], name=e["name"], path=e["path"], status=st,
                        last=f"{mv[-1][0]} {mv[-1][1]}: {mv[-1][2]}" if mv else "", scenes=planned))
    return out


def move_thread(P, ref: str, sid: str, move: str, text: str) -> str:
    from dependencies import status
    e = entity(P, ref, "thread")
    if not e:
        raise Refused(f"No plot thread '{ref}'")
    if move not in MOVES:
        raise Refused(f"Movement must be one of: {', '.join(MOVES)}")
    sid = outline.scene(P, sid)["id"]
    if status(P, f"log:{sid}") != "approved":
        raise Refused(f"{sid} Logic Log is not approved; thread movements follow approved scenes")
    body = P.text(e["path"])
    line = f"- [{sid}] {move}: {' '.join(text.split())}"
    same = re.compile(rf"^-\s+\[{sid}\]\s+{move}:.*$", re.M)
    if same.search(body):
        body = same.sub(lambda m: line, body, count=1)
    elif re.search(r"^## Movements\s*$", body, re.M):
        head, _, tail = body.partition("## Movements")
        m = re.search(r"^## ", tail, re.M)
        cut = m.start() if m else len(tail)
        body = f"{head}## Movements{tail[:cut].rstrip()}\n{line}\n" + ("\n" + tail[cut:] if m else "")
    else:
        body = body.rstrip() + f"\n\n## Movements\n\n{line}\n"
    P.write(e["path"], body)
    return e["path"]


# --- timeline -------------------------------------------------------------------------------

def events(P) -> list[dict]:
    """Off-page events from Memory/Timeline/Events.md: '- Day N | what happened | who, who'"""
    out = []
    for m in re.finditer(r"^-\s+Day\s+(-?[\d.]+)\s*\|\s*([^|\n]+)(?:\|\s*(.*))?$",
                         re.sub(r"<!--.*?-->", "", P.text(EVENTS) or "", flags=re.S), re.M):
        out.append(dict(day=float(m.group(1)), what=m.group(2).strip(), who=(m.group(3) or "").strip()))
    return out


def timeline(P) -> list[str]:
    rows = [(s["daynum"], s["pos"], f"{s['id']} {s['title']} | {s['time'] or '-'} | "
             f"{s['location'] or '-'} | {s['pov'] or '-'}{' | flashback' if s['flashback'] else ''}")
            for s in outline.chronological(P)]
    rows += [(e["day"], 0, f"[off-page] {e['what']}{' | ' + e['who'] if e['who'] else ''}")
             for e in events(P)]
    rows.sort(key=lambda r: (r[0] is not None, r[0] or 0, r[1]))
    return [f"{'Day ' + format(d, 'g') if d is not None else 'Undated'}: {t}" for d, _, t in rows]


def check_timeline(P) -> list[dict]:
    out, prev, slots = [], None, {}
    for s in outline.scenes(P):
        if s["day"] and not re.fullmatch(r"-?\d+(\.\d+)?", s["day"]):
            out.append(dict(level="error", where=s["id"], msg=f"Day '{s['day']}' is not a number"))
            continue
        if s["daynum"] is None:
            continue
        if prev and s["daynum"] < prev["daynum"] and not s["flashback"]:
            out.append(dict(level="error", where=s["id"], msg=(
                f"Day {s['daynum']:g} precedes {prev['id']} (Day {prev['daynum']:g}) "
                "without 'Flashback: yes'")))
        if not s["flashback"]:
            prev = s
        if s["day"] and s["time"] and s["location"]:
            for c in {char_id(P, c) for c in [s["pov"], *s["cast"]] if c}:
                slot = (c, s["daynum"], s["time"].lower())
                other = slots.setdefault(slot, s)
                if other["location"].lower() != s["location"].lower():
                    out.append(dict(level="error", where=s["id"], msg=(
                        f"{c} is also at {other['location']} in {other['id']} "
                        f"(Day {s['daynum']:g}, {s['time']})")))
    return out


# --- proposals ------------------------------------------------------------------------------

def proposals(P, state: str | None = "pending") -> list[dict]:
    out = []
    for rel in files(P, "proposal"):
        meta = frontmatter(P.text(rel))[0]
        if "id" in meta and (state is None or meta.get("status") == state):
            out.append(dict(id=meta["id"], title=meta.get("title", ""), status=meta.get("status", ""),
                            source=meta.get("source", ""), target=meta.get("target", ""), path=rel))
    return out


def propose(P, title: str, target: str, source: str, body: str) -> dict:
    if not body.strip():
        raise Refused("A proposal needs a body")
    used = [int(p["id"][1:]) for p in proposals(P, None) if re.fullmatch(r"P\d+", p["id"])]
    pid = f"P{max(used, default=0) + 1:03d}"
    rel = f"Proposals/{pid} - {safe_name(title)}.md"
    P.write(rel, f"---\nid: {pid}\ntitle: {title}\nstatus: pending\nsource: {source}\n"
                 f"target: {target}\ncreated: {time.strftime('%Y-%m-%d')}\n---\n# {title}\n\n{body}")
    return dict(id=pid, path=rel)


def decide(P, pid: str, state: str, note: str) -> dict:
    """approved = the author agrees; applied = the target document now contains it."""
    hit = next((p for p in proposals(P, None) if p["id"].lower() == pid.lower()), None)
    if not hit:
        raise Refused(f"No proposal {pid}")
    allowed = {"approved": ("pending", "rejected"), "rejected": ("pending", "approved"),
               "applied": ("approved",)}[state]
    if hit["status"] not in allowed:
        raise Refused(f"{hit['id']} is {hit['status']}; cannot mark it {state}")
    P.write(hit["path"], set_meta(P.text(hit["path"]), status=state, note=note or "-",
                                  decided=time.strftime("%Y-%m-%d")))
    return {**hit, "status": state}


def summary_text(P, sid: str) -> str:
    return content(P.text(outline.scene_path(P, sid, "summary")) or "")
