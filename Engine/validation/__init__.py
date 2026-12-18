"""Deterministic validation. Anything requiring literary or psychological judgement is out of scope.

level: error = a structural rule is broken; warn = probably wrong; note = candidate for judgement."""
from __future__ import annotations

import json
import re

from core import (BEATS, GLOSSARY, LOG_SECTIONS, OUTLINE, PREMISE, blank, frontmatter, parse_log,
                  scene_id, sections, sha)
from indexing import entities, entity, files, outline

RULES_VERSION = 1
FIRST = r"\b(I|I'm|I'd|I'll|I've|me|my|(?<!the )(?<!a )mine|myself|we|us|our|ours|ourselves)\b"
FILTERS = (r"\b(?:[Ss]he|[Hh]e|[Tt]hey{names})\s+(?:(?:had|could|just|then|only|suddenly)\s+)?"
           r"(thought|noticed|noted|felt|feel|realised|realized|saw|see|looked at|heard|hear|watched|"
           r"wondered|knew|sensed|observed|remembered|recognised|recognized)\b")


def finding(level, where, msg):
    return {"level": level, "where": where, "msg": msg}


def sentence_count(s: str) -> int:
    s = re.sub(r"\b(Mr|Mrs|Ms|Dr|St|vs|etc)\.", r"\1", s)
    s = re.sub(r"\.{3}|…", ",", s)
    return len(re.findall(r"[.!?]+[\"'”’)]*(?=\s+[\"'“‘(]?[A-Z]|\s*$)", s)) or bool(s.strip())


def strip_dialogue(line: str) -> str:
    """Blank out quoted speech. An unclosed quote runs to the end of its paragraph."""
    line = re.sub(r"“[^”]*(?:”|$)", " ", line)
    line = re.sub(r'"[^"]*(?:"|$)', " ", line)
    return re.sub(r"(?:(?<=^)|(?<=[\s(—–]))[‘'](?=\S).+?[’'](?=[\s.,;:!?)—–]|$)", " ", line)


# --- Logic Logs -----------------------------------------------------------------------------

def check_log(P, sid: str) -> list[dict]:
    s = outline.scene(P, sid)
    rel = outline.scene_path(P, s["id"], "log")
    text = P.text(rel)
    if text is None:
        return [finding("error", s["id"], "no Logic Log")]
    log, out, where = parse_log(text), [], s["id"]
    err = lambda m: out.append(finding("error", where, m))
    warn = lambda m: out.append(finding("warn", where, m))

    if log["id"] != s["id"]:
        err(f"scene heading must be '## {s['id']} — {s['title']}'")
    elif log["title"] != s["title"]:
        err(f"title '{log['title']}' differs from outline '{s['title']}'")
    if rel != outline.expected(s, "log"):
        err(f"file should be {outline.expected(s, 'log')}")
    missing = [b for b in BEATS if b not in log["order"]]
    if missing:
        err(f"missing beats: {', '.join(missing)}")
    dupes = sorted({b for b in log["order"] if log["order"].count(b) > 1})
    if dupes:
        err(f"duplicated beats: {', '.join(dupes)}")
    extra = [b for b in log["order"] if b not in BEATS]
    if extra:
        err(f"unknown beats: {', '.join(extra)}")
    if not (missing or dupes or extra) and log["order"] != BEATS:
        err("beats are out of order")
    for b in BEATS:
        v = log["beats"].get(b)
        if v is None:
            continue
        if not re.search(r"\w", v) or re.fullmatch(r"(?i)\W*(todo|tbd|tbc)\W*", v):
            err(f"{b} is empty")
            continue
        if sentence_count(v) > 2:
            warn(f"{b} runs to about {sentence_count(v)} sentences (limit 2)")
        first = re.search(FIRST, strip_dialogue(v))
        if b == "Background" and first:
            warn("Background should be third person")
        if b != "Background" and not first:
            warn(f"{b} does not read as first person")
    belief = log["beats"].get("Belief", "").lower()
    if belief and not (re.search(r"\bif\b", belief) and "because" in belief):
        warn("Belief does not follow 'If I do X, then Y will happen, because Z'")
    if not log["movement"]:
        err("Movement is missing or empty")
    if [h for h in log["headings"] if h in LOG_SECTIONS] != LOG_SECTIONS:
        err(f"top-level sections must be, in order: {', '.join(LOG_SECTIONS)}")
    for h in LOG_SECTIONS[1:4]:
        body = next((x["body"] for x in sections(text) if x["heading"] == h), None)
        if body == "":
            warn(f"'{h}' is empty")
    if P.text(outline.scene_path(P, s["id"], "prep")) is None:
        warn("no scene preparation in Memory/Scene States")
    return out


# --- manuscripts ----------------------------------------------------------------------------

def glossary(P) -> list[dict]:
    """Entries: '- **Term** — definition (avoid: variant, variant)'"""
    out = []
    for m in re.finditer(r"^-\s+\*\*(.+?)\*\*\s*[—–:-]+\s*(.*)$",
                         re.sub(r"<!--.*?-->", "", P.text(GLOSSARY) or "", flags=re.S), re.M):
        avoid = re.search(r"\(avoid:\s*([^)]+)\)", m.group(2))
        out.append(dict(term=m.group(1), line=m.group(0),
                        avoid=[a.strip() for a in avoid.group(1).split(",")] if avoid else []))
    return out


def check_prose(P, sid: str) -> list[dict]:
    from dependencies import status
    s = outline.scene(P, sid)
    rel = outline.scene_path(P, s["id"], "prose")
    text = P.text(rel)
    if text is None:
        return [finding("error", s["id"], "no manuscript")]
    out, where = [], s["id"]
    if rel != outline.expected(s, "prose"):
        out.append(finding("error", where, f"file should be {outline.expected(s, 'prose')}"))
    st = status(P, f"log:{s['id']}")
    if st != "approved":
        out.append(finding("error", where, f"Logic Log is {st}; prose has no current authority"))
    body = re.sub(r"<!--.*?-->", blank, text, flags=re.S)
    lines = body.split("\n")
    title = next((l for l in lines if l.strip()), "")
    if not re.match(rf"#\s+{s['id']}\s*[—–-]+\s*{re.escape(s['title'])}\s*$", title):
        out.append(finding("error", where, f"first line must be '# {s['id']} — {s['title']}'"))
    labels = {b.lower() for b in BEATS} | {"movement", "scene structure"}
    names = {w for e in entities(P, "character") for n in [e["name"], *e["aliases"]]
             for w in [n, n.split()[0]] if w and w.lower() not in ("the", "lord", "lady")}
    filt = re.compile(FILTERS.replace("{names}", "".join("|" + re.escape(n) for n in sorted(names))))
    avoid = [(a, g["term"]) for g in glossary(P) for a in g["avoid"] if a]
    first, filtered = [], []
    for n, line in enumerate(lines, 1):
        label = re.match(r"#+\s+(.*?)\s*$", line) or re.match(r"\*\*(.+?):?\*\*:?", line)
        if label and label.group(1).rstrip(":").lower() in labels:
            out.append(finding("error", f"{where}:{n}", f"Logic Log label in prose: {label.group(1)}"))
        if line.startswith("#"):
            continue
        narr = strip_dialogue(line)
        if re.search(FIRST, narr):
            first.append(f"{n} ({re.search(FIRST, narr).group(0)})")
        filtered += [f"{n} ({m.group(0)})" for m in filt.finditer(narr)]
        for a, term in avoid:
            if re.search(rf"\b{re.escape(a)}\b", line, re.I):
                out.append(finding("warn", f"{where}:{n}", f"'{a}': established term is '{term}'"))
    if first:
        out.append(finding("warn", where, f"first person outside dialogue, lines: {_cap(first)}"))
    if filtered:
        out.append(finding("note", where,
                           f"filter-phrase candidates (keep if perception matters): {_cap(filtered)}"))
    return out


def _cap(items, n=15):
    return ", ".join(items[:n]) + (f" … {len(items) - n} more" if len(items) > n else "")


# --- project conventions --------------------------------------------------------------------

def check_files(P) -> list[dict]:
    from dependencies import ref_paths, status
    out, every = [], outline.scenes(P, True)
    ids = [s["id"] for s in every]
    for d in sorted({i for i in ids if ids.count(i) > 1}):
        out.append(finding("error", OUTLINE, f"{d} appears more than once"))
    for s in every:
        if not s["part"]:
            out.append(finding("error", s["id"], "is not under a '## Part' heading"))
    for what in ("log", "prose"):
        for sid, paths in outline.on_disk(P, what).items():
            if sid == "?":
                out += [finding("error", p, "name must start with a scene ID") for p in paths]
            elif sid not in ids:
                out.append(finding("error", paths[0], "scene is not in the outline"))
            else:
                if len(paths) > 1:
                    out.append(finding("error", sid, f"has {len(paths)} {what} files"))
                want = outline.expected(next(s for s in every if s["id"] == sid), what)
                if paths[0] != want:
                    out.append(finding("error", paths[0], f"should be {want}"))
    logs = outline.on_disk(P, "log")
    for sid in outline.on_disk(P, "prose"):
        if sid != "?" and sid not in logs:
            out.append(finding("error", sid, "manuscript has no Logic Log"))
        elif sid in ids and status(P, f"log:{sid}") == "draft":
            out.append(finding("error", sid, "manuscript exists but its Logic Log was never approved"))
    for s in outline.scenes(P):
        if not s["pov"]:
            out.append(finding("warn", s["id"], "no POV"))
        for c in [s["pov"], *s["cast"]]:
            if c and not entity(P, c, "character"):
                out.append(finding("warn", s["id"], f"no character document for '{c}'"))
        if s["location"] and not entity(P, s["location"], "world"):
            out.append(finding("warn", s["id"], f"no worldbuilding document for '{s['location']}'"))
        for t in s["threads"]:
            if not entity(P, t, "thread"):
                out.append(finding("warn", s["id"], f"no plot thread '{t}'"))
        out += [finding("error", s["id"], f"canon reference '{r}' does not resolve")
                for r in ref_paths(P, s["canon"])[1]]
    groups = {}
    for e in entities(P):
        group = "ref" if e["kind"] in ("character", "world", "thread") else e["kind"]
        groups.setdefault((group, e["id"]), []).append(e["path"])
    for (g, i), paths in groups.items():
        if len(paths) > 1:
            out.append(finding("error", i, f"ID used by {len(paths)} documents: {', '.join(paths)}"))
    return out


# --- runner ---------------------------------------------------------------------------------

def run(P, scope: str = "all", target: str | None = None, force: bool = False) -> list[dict]:
    """scope: log | prose | files | deps | timeline | state | all. Unchanged files are not re-checked."""
    from dependencies import scene_order_issues, status
    from memory import check_timeline, states
    out = []
    for what, fn in (("log", check_log), ("prose", check_prose)):
        if scope not in (what, "all"):
            continue
        known = [s["id"] for s in outline.scenes(P)]
        todo = [scene_id(target)] if target else [i for i in known if i in outline.on_disk(P, what)]
        for sid in todo:
            s = outline.scene(P, sid)
            rel = outline.scene_path(P, sid, what)
            extra = [P.text(GLOSSARY) or "", status(P, f"log:{sid}"),
                     repr([(e["name"], e["aliases"]) for e in entities(P, "character")])]
            has_prep = P.text(outline.scene_path(P, sid, "prep")) is not None
            key = sha(repr((RULES_VERSION, what, rel, P.text(rel), s["title"], s["part"], has_prep,
                            extra if what == "prose" else "")))
            row = P.db.execute("SELECT findings FROM checks WHERE path=? AND key=?", (rel, key)).fetchone()
            if row and not force:
                P.metric["validations_cached"] += 1
                out += json.loads(row[0])
                continue
            P.metric["validations"] += 1
            found = fn(P, sid)
            P.db.execute("INSERT OR REPLACE INTO checks VALUES(?,?,?)", (rel, key, json.dumps(found)))
            P.db.commit()
            out += found
    for name, fn in (("files", check_files), ("deps", scene_order_issues),
                     ("timeline", check_timeline), ("state", states.check)):
        if scope in (name, "all"):
            P.metric["validations"] += 1
            out += fn(P)
    return out


def foundations(P) -> dict[str, str]:
    """Approval status of the foundation and storyline documents."""
    from dependencies import status
    return {f.rsplit("/", 1)[-1][:-3]: status(P, f"file:{f}")
            for k in ("foundation", "storyline", "outline") for f in files(P, k)}


def novel_title(P) -> str:
    return frontmatter(P.text(PREMISE) or "")[0].get("title") or "Untitled"
