"""Character state: approved per-scene changes, folded in story order to give state at any scene.

Memory/Character States/<id>.md holds '## start' and '## S12' blocks of lines:
    - category: value            single-valued (latest wins)
    - category[key]: value       keyed (latest wins per key); value '-' ends the entry
"""
from __future__ import annotations

import re

from core import Refused, frontmatter, scene_id, sections, sha, slug
from indexing import char_id, entities, entity, outline

SINGLE = {"status": "alive / dead / missing", "location": "where they are", "arc": "arc position",
          "desire": "deep desire", "misbelief": "current form of the misbelief",
          "fear": "governing fear", "protection": "protective behaviour in use",
          "emotion": "emotional state", "physical": "bodily condition",
          "realization": "what the last scene left them believing"}
KEYED = {"knows": "true and known to them", "believes": "SUBJECTIVE: may be false",
         "suspects": "SUBJECTIVE: uncertain", "ignorant": "true but unknown to them",
         "relationship": "keyed by character", "possesses": "objects", "promise": "owed or given",
         "debt": "owed or held", "conflict": "unresolved"}
SUBJECTIVE = {"believes", "suspects", "misbelief", "realization"}
LINE = re.compile(r"-\s+(\w+)(?:\[([^\]]+)\])?:\s*(.*)$")


def parse_line(line: str) -> tuple[str, str, str]:
    m = LINE.match(line.strip())
    if not m:
        raise Refused(f"Not a state line: '{line.strip()}' (expected '- category[key]: value')")
    cat, key, val = m.group(1).lower(), m.group(2), m.group(3).strip()
    if cat in SINGLE:
        if key:
            raise Refused(f"'{cat}' holds one value and takes no [key]")
        return cat, "", val
    if cat not in KEYED:
        raise Refused(f"Unknown state category '{cat}'. Use: {', '.join([*SINGLE, *KEYED])}")
    if not key:
        raise Refused(f"'{cat}' needs a short stable key, e.g. {cat}[forged-ledger]: ...")
    return cat, slug(key), val


def blocks(P, cid: str) -> tuple[dict[str, list], list[str]]:
    """({scene id or 'start': [(cat,key,val)]}, problems)"""
    def build():
        e, out, bad = entity(P, cid, "state"), {}, []
        if not e:
            return out, bad
        for s in sections(P.text(e["path"])):
            if s["level"] != 2:
                continue
            name = s["heading"].lower()
            name = name if name == "start" else name.upper()
            rows = out.setdefault(name, [])
            for line in s["body"].split("\n"):
                if line.strip():
                    try:
                        rows.append(parse_line(line))
                    except Refused as ex:
                        bad.append(f"{name}: {ex}")
        return out, bad
    e = entity(P, cid, "state")
    if e:
        P.text(e["path"])
    return P.once(("state", cid), build)


def fold(P, cid: str, at: str | None = None, after: bool = False) -> dict:
    """State entering scene `at` (or leaving it, with after=True); the latest state if omitted.

    Returns {(category, key): (value, scene)}."""
    order = [s["id"] for s in outline.chronological(P)]
    if at:
        sid = outline.scene(P, at)["id"]
        if sid not in order:
            raise Refused(f"{sid} is cut")
        order = order[:order.index(sid) + (1 if after else 0)]
    data, state = blocks(P, cid)[0], {}
    for sc in ["start", *order]:
        for cat, key, val in data.get(sc, []):
            if val == "-":
                state.pop((cat, key), None)
                continue
            state[(cat, key)] = (val, sc)
            if cat == "knows":  # learning something ends ignorance and suspicion of it
                state.pop(("ignorant", key), None)
                state.pop(("suspects", key), None)
    return state


def render(state: dict, only=None) -> str:
    out = []
    for cat in [*SINGLE, *KEYED]:
        if only and cat not in only:
            continue
        for (c, key), (val, sc) in state.items():
            if c == cat:
                mark = " (subjective)" if cat in SUBJECTIVE else ""
                out.append(f"- {cat}{f'[{key}]' if key else ''}{mark}: {val} ({sc})")
    return "\n".join(out)


def record(P, sid: str, who: str, body: str) -> str:
    """Replace one character's block for one scene. Requires an approved Logic Log."""
    from dependencies import record as record_node
    from dependencies import status
    from indexing import refresh
    if sid.lower() != "start":
        sid = outline.scene(P, sid)["id"]
        st = status(P, f"log:{sid}")
        if st != "approved":
            raise Refused(f"{sid} Logic Log is {st}; only approved scenes change persistent state")
    else:
        sid = "start"
    e = entity(P, who, "character")
    if not e:
        raise Refused(f"No character document for '{who}'")
    rows = [parse_line(l) for l in body.split("\n") if l.strip()]
    if not rows:
        raise Refused("No state lines given")
    cid, name = e["id"], e["name"]
    lines = [f"- {c}{f'[{k}]' if k else ''}: {v}" for c, k, v in rows]
    have = entity(P, cid, "state")
    rel = have["path"] if have else f"Memory/Character States/{cid}.md"
    text = P.text(rel) or f"---\ncharacter: {cid}\n---\n# State — {name}\n"
    block = f"## {sid}\n\n" + "\n".join(lines) + "\n"
    pat = re.compile(rf"^## {sid}[ \t]*\n.*?(?=^## |\Z)", re.M | re.S | re.I)
    if pat.search(text):
        text = pat.sub(lambda m: block + "\n", text, count=1)
    else:
        text = text.rstrip() + "\n\n" + block
    P.write(rel, text)
    refresh(P)
    if sid != "start":  # remember which version of the Logic Log these changes came from
        record_node(P, f"state:{sid}", "state recorded")
        P.save_ledger()
    return rel


def scene_sha(P, sid: str) -> str | None:
    """Hash of every character's recorded changes for one scene."""
    rows = [(e["id"], blocks(P, e["id"])[0].get(scene_id(sid))) for e in entities(P, "state")]
    rows = [r for r in rows if r[1]]
    return sha(repr(rows)) if rows else None


def who_knows(P, key: str) -> list[str]:
    key, out = slug(key), []
    order = ["start", *(s["id"] for s in outline.chronological(P))]
    for e in entities(P, "state"):
        data = blocks(P, e["id"])[0]
        for sc in order:
            for cat, k, val in data.get(sc, []):
                if k == key and cat in ("knows", "believes", "suspects", "ignorant"):
                    out.append(f"{sc} {e['id']} {cat}: {val}")
    return out


def check(P) -> list[dict]:
    """Deterministic state findings only; whether a change is psychologically earned is judgement."""
    out = []
    every = {s["id"] for s in outline.scenes(P, True)}
    order = outline.chronological(P)
    seen: dict[str, str] = {}
    for e in entities(P, "state"):
        cid = e["id"]
        if cid in seen:
            out.append(dict(level="error", where=e["path"], msg=f"second state file for {cid}"))
        seen[cid] = e["path"]
        if not entity(P, cid, "character"):
            out.append(dict(level="error", where=e["path"], msg=f"no character document for {cid}"))
        data, bad = blocks(P, cid)
        out += [dict(level="error", where=e["path"], msg=b) for b in bad]
        out += [dict(level="error", where=e["path"], msg=f"block for unknown scene {b}")
                for b in data if b != "start" and b not in every]
        open_, learned, gone = set(), {}, None
        for sc in ["start", *(s["id"] for s in order)]:
            s = next((x for x in order if x["id"] == sc), None)
            if gone and s and cid in {char_id(P, c) for c in [s["pov"], *s["cast"]] if c}:
                out.append(dict(level="error", where=sc,
                                msg=f"{cid} appears but is {gone[0]} since {gone[1]}"))
            for cat, key, val in data.get(sc, []):
                if cat == "status":
                    gone = (val, sc) if val.lower().startswith("dead") else None
                if val == "-":
                    if (cat, key) not in open_:
                        out.append(dict(level="warn", where=f"{cid} {sc}",
                                        msg=f"ends {cat}[{key}], which was not open"))
                    open_.discard((cat, key))
                    continue
                if cat == "knows" and key in learned:
                    out.append(dict(level="warn", where=f"{cid} {sc}",
                                    msg=f"learns [{key}] again (already known since {learned[key]})"))
                if cat == "ignorant" and key in learned:
                    out.append(dict(level="warn", where=f"{cid} {sc}",
                                    msg=f"ignorant of [{key}], known since {learned[key]}"))
                if cat == "knows":
                    learned.setdefault(key, sc)
                open_.add((cat, key))
    return out
