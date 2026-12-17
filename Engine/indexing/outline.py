"""Master Scene Outline: the single authority for scene identity, order, part and scene metadata."""
from __future__ import annotations

import re

from core import OUTLINE, Refused, blank, clean, safe_name, scene_id, sha, split_list

HEAD = re.compile(r"^###\s+(S\d+)\s*[—–-]+\s*(.+?)\s*$")
FIELDS = ["POV", "Location", "Day", "Time", "Cast", "Threads", "Canon", "Follows", "Chapter",
          "Flashback", "Status"]
LISTS = {"cast", "threads", "canon"}
FOLDERS = {"log": "Logic Logs", "prose": "Manuscripts"}


def scenes(P, include_cut=False) -> list[dict]:
    every = P.once("scenes", lambda: _parse(P))
    P.text(OUTLINE)  # keep it registered as a dependency of whatever is being built
    return [s for s in every if include_cut or s["status"].lower() != "cut"]


def _parse(P):
    text = re.sub(r"<!--.*?-->", blank, P.text(OUTLINE) or "", flags=re.S)
    known = {f.lower() for f in FIELDS}
    out, part, cur = [], "", None
    for n, line in enumerate(text.split("\n"), 1):
        if re.match(r"##\s", line):
            part, cur = line[2:].strip(), None
            continue
        m = HEAD.match(line)
        if m:
            cur = {"id": m.group(1), "title": m.group(2), "part": part, "line": n, "lines": [],
                   **{f: [] if f in LISTS else "" for f in known}}
            out.append(cur)
            continue
        if cur is None:
            continue
        cur["lines"].append(line)
        f = re.match(r"-\s+(?:\*\*)?([A-Za-z]+)(?:\*\*)?:(?:\*\*)?\s*(.*)$", line)
        if f and f.group(1).lower() in known:
            k, v = f.group(1).lower(), f.group(2).strip()
            cur[k] = split_list(v) if k in LISTS else v
    carried = None
    for i, s in enumerate(out):
        s["pos"], s["text"] = i + 1, clean("\n".join(s.pop("lines")))
        try:
            s["daynum"] = float(s["day"]) if s["day"] else carried
        except ValueError:
            s["daynum"] = carried
        s["flashback"] = s["flashback"].lower() in ("yes", "true")
        if not s["flashback"]:
            carried = s["daynum"]
        s["follows"] = [scene_id(x) for x in split_list(s["follows"]) if re.fullmatch(r"[sS]?\d+", x)]
    return out


def scene(P, sid: str) -> dict:
    sid = scene_id(sid)
    hit = next((s for s in scenes(P, True) if s["id"] == sid), None)
    if not hit:
        raise Refused(f"{sid} is not in the Master Scene Outline")
    return hit


def entry_text(s: dict) -> str:
    """Outline entry as shown in packs: no empty fields, no bookkeeping fields."""
    keep = [l for l in s["text"].split("\n")
            if not re.match(r"-\s+(Status|Chapter):", l) and not re.match(r"-\s+[A-Za-z]+:\s*$", l)]
    return clean("\n".join(keep))


def entry_sha(s: dict) -> str:
    return sha(entry_text(s))


def chronological(P) -> list[dict]:
    """Story-time order (Day, then narrative position); flashbacks sort to when they happened."""
    return sorted(scenes(P), key=lambda s: (
        s["daynum"] if s["daynum"] is not None else float("-inf"), s["pos"]))


def neighbours(P, sid: str) -> dict:
    s, ss = scene(P, sid), scenes(P)
    ids = [x["id"] for x in ss]
    if s["id"] not in ids:
        raise Refused(f"{s['id']} is cut")
    i = ids.index(s["id"])
    pov = s["pov"].lower()
    by_id = {x["id"]: x for x in ss}

    def same(seq):
        return next((x for x in seq if pov and x["pov"].lower() == pov), None)

    prev_pov = next((by_id[f] for f in s["follows"] if f in by_id), None) or same(reversed(ss[:i]))
    next_pov = next((x for x in ss if s["id"] in x["follows"]), None) or same(ss[i + 1:])
    return {"prev": ss[i - 1] if i else None, "next": ss[i + 1] if i + 1 < len(ss) else None,
            "prev_pov": prev_pov, "next_pov": next_pov}


def expected(s: dict, what: str) -> str:
    return f"{FOLDERS[what]}/{s['part']}/{s['id']} - {safe_name(s['title'])}.md"


def scene_path(P, sid: str, what: str) -> str:
    """Path of a scene document; an existing file with the same ID wins over the expected name."""
    sid = scene_id(sid)
    if what == "prep":
        return f"Memory/Scene States/{sid}.md"
    if what == "summary":
        return f"Memory/Scene Summaries/{sid}.md"
    found = on_disk(P, what).get(sid)
    return found[0] if found else expected(scene(P, sid), what)


def on_disk(P, what: str) -> dict[str, list[str]]:
    from indexing import files

    def build():
        out = {}
        for rel in files(P, what):
            m = re.match(r"(S\d+)\b", rel.rsplit("/", 1)[-1])
            out.setdefault(m.group(1) if m else "?", []).append(rel)
        return out
    return P.once(("disk", what), build)


# --- editing --------------------------------------------------------------------------------

def _blocks(text):
    lines = text.split("\n")
    marks = [i for i, l in enumerate(lines) if re.match(r"##\s", l) or HEAD.match(l)]
    spans = {}
    for a, b in zip(marks, marks[1:] + [len(lines)]):
        m = HEAD.match(lines[a])
        if m:
            spans[m.group(1)] = (a, b)
    return lines, spans


def _insert(text, block: list[str], part: str, after: str | None, before: str | None) -> str:
    lines, spans = _blocks(text)
    if after or before:
        key = scene_id(after or before)
        if key not in spans:
            raise Refused(f"{key} is not in the outline")
        at = spans[key][1] if after else spans[key][0]
    else:
        heads = [i for i, l in enumerate(lines) if re.match(r"##\s", l)]
        hit = next((i for i in heads if lines[i][2:].strip() == part), None)
        if hit is None:
            lines += ["", f"## {part}", ""]
            at = len(lines)
        else:
            at = next((i for i in heads if i > hit), len(lines))
    lines[at:at] = ["", *block, ""]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines))


def create(P, title, part, after=None, before=None, purpose="", **fields) -> dict:
    used = [int(s["id"][1:]) for s in scenes(P, True)]
    used += [int(k[1:]) for w in ("log", "prose") for k in on_disk(P, w) if k != "?"]
    sid = f"S{max(used, default=0) + 1:02d}"  # IDs are never reused or renumbered
    block = [f"### {sid} — {title}", ""]
    block += [f"- {f}: {fields.get(f.lower()) or ''}".rstrip() for f in FIELDS[:7]]
    block += [f"- {f}: {fields[f.lower()]}" for f in FIELDS[7:] if fields.get(f.lower())]
    block += ["", purpose or "<!-- Purpose: what changes externally, and what the scene tests. -->"]
    text = P.text(OUTLINE) or "# Master Scene Outline\n"
    P.write(OUTLINE, _insert(text, block, part, after, before))
    return scene(P, sid)


def relocate(P, sid, title=None, part=None, after=None, before=None) -> dict:
    """Rename and/or move a scene, keeping outline, log, manuscript and approvals aligned."""
    from dependencies import node_sha
    from indexing import refresh
    s = scene(P, sid)
    sid, entries = s["id"], P.ledger["entries"]
    if sid in {scene_id(x) for x in (after, before) if x}:
        raise Refused("A scene cannot be moved relative to itself")
    keys = [f"{w}:{sid}" for w in ("log", "prose")]
    was_current = [k for k in keys if k in entries and entries[k]["sha"] == node_sha(P, k)]
    old = {w: scene_path(P, sid, w) for w in ("log", "prose")}
    old = {w: r for w, r in old.items() if P.path(r).is_file()}

    text = P.text(OUTLINE)
    lines, spans = _blocks(text)
    a, b = spans[sid]
    block, rest = lines[a:b], lines[:a] + lines[b:]
    if title:
        block[0] = f"### {sid} — {title}"
    if after or before or (part and part != s["part"]):
        text = _insert("\n".join(rest), block, part or s["part"], after, before)
    else:
        text = "\n".join(lines[:a] + block + lines[b:])
    P.write(OUTLINE, text)

    s = scene(P, sid)
    targets = {w: expected(s, w) for w in old}
    clash = [targets[w] for w in old if targets[w] != old[w] and P.path(targets[w]).exists()]
    if clash:
        raise Refused(f"{clash[0]} already exists; outline updated but files were not moved")
    for w, src in old.items():
        if title:
            P.write(src, re.sub(rf"^(#+\s+){sid}\s*[—–-]+\s*.+$",
                                lambda m: f"{m.group(1)}{sid} — {title}",
                                P.text(src), count=1, flags=re.M))
        if targets[w] != src:
            P.path(targets[w]).parent.mkdir(parents=True, exist_ok=True)
            P.path(src).rename(P.path(targets[w]))
    refresh(P)
    for k in was_current:  # renaming is not a narrative change, so a valid approval stays valid
        P.ledger["entries"][k]["sha"] = node_sha(P, k)
    if was_current:
        P.save_ledger()
    return scene(P, sid)
