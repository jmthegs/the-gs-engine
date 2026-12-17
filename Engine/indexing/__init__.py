"""Derived SQLite index. Everything here can be deleted and rebuilt from the Markdown files."""
from __future__ import annotations

import os
import re
import sqlite3

from core import (CONTENT_DIRS, Refused, clean, content, frontmatter, kind_of, parse_log, scene_id,
                  sections, sha, slug, subtree)

SCHEMA = 3
DDL = """
CREATE TABLE files(path TEXT PRIMARY KEY, mtime INTEGER, size INTEGER, sha TEXT, kind TEXT);
CREATE TABLE sections(path TEXT, heading TEXT, start INTEGER, end INTEGER, chars INTEGER);
CREATE TABLE entities(eid TEXT, kind TEXT, name TEXT, aliases TEXT, path TEXT);
CREATE TABLE checks(path TEXT PRIMARY KEY, key TEXT, findings TEXT);
CREATE VIRTUAL TABLE fts USING fts5(path UNINDEXED, heading, body, kind UNINDEXED,
                                    tokenize='porter unicode61');
CREATE INDEX s_path ON sections(path);
"""
TABLES = ("files", "sections", "entities", "fts", "checks")
REF_KINDS = ("character", "world", "thread")
# Lower ranks first when relevance is comparable.
AUTHORITY = {"foundation": 0, "character": 0, "world": 0, "storyline": 1, "arc": 1, "thread": 1,
             "outline": 2, "log": 3, "voice": 3, "style": 3, "prep": 4, "state": 4, "timeline": 4,
             "summary": 5, "prose": 6, "proposal": 7}


def _open(P):
    path = P.root / ".engine" / "index.sqlite"
    path.parent.mkdir(exist_ok=True)
    for _ in range(2):
        db = sqlite3.connect(path, timeout=15)
        try:
            v = db.execute("PRAGMA user_version").fetchone()[0]
            if v == SCHEMA:
                return db
            if v == 0 and not db.execute("SELECT 1 FROM sqlite_master").fetchone():
                db.executescript(DDL + f"PRAGMA user_version={SCHEMA};")
                return db
        except sqlite3.DatabaseError:
            pass
        db.close()            # old schema or damaged: derived data, so start again
        path.unlink()
    raise Refused("Could not create the index in .engine/")


def refresh(P) -> dict:
    """Incrementally bring the index up to date. Runs automatically before every command."""
    if P.db is None:
        P.db = _open(P)
    P.invalidate()  # files may have been edited outside this process
    db = P.db
    known = {r[0]: r[1:] for r in db.execute("SELECT path,mtime,size,sha FROM files")}
    seen, changed = set(), 0
    for top in CONTENT_DIRS:
        for folder, _, names in os.walk(P.root / top):
            for n in names:
                rel = P.rel(os.path.join(folder, n))
                kind = kind_of(rel) if n.endswith(".md") else None
                if not kind:
                    continue
                seen.add(rel)
                st = os.stat(os.path.join(folder, n))
                old = known.get(rel)
                if old and old[0] == st.st_mtime_ns and old[1] == st.st_size:
                    continue
                text = P.text(rel)
                digest = sha(text)
                if old and old[2] == digest:
                    db.execute("UPDATE files SET mtime=?,size=? WHERE path=?",
                               (st.st_mtime_ns, st.st_size, rel))
                    continue
                P.snapshot(rel)  # every version the engine sees stays recoverable, hook or no hook
                _drop(db, rel)
                _add(db, rel, kind, text, digest, st)
                changed += 1
    gone = set(known) - seen
    for rel in gone:
        _drop(db, rel)
    db.commit()
    P.invalidate()
    P.reads.clear()
    return {"files": len(seen), "updated": changed, "removed": len(gone)}


def rebuild(P) -> dict:
    if P.db is None:
        P.db = _open(P)
    for t in TABLES:  # emptied in place: the file may be open in another process
        P.db.execute(f"DELETE FROM {t}")
    P.db.commit()
    return refresh(P)


def _drop(db, rel):
    for t in TABLES:
        db.execute(f"DELETE FROM {t} WHERE path=?", (rel,))


def _add(db, rel, kind, text, digest, st):
    db.execute("INSERT INTO files VALUES(?,?,?,?,?)", (rel, st.st_mtime_ns, st.st_size, digest, kind))
    meta, _ = frontmatter(text)
    stem = rel.rsplit("/", 1)[-1][:-3]
    if kind in ("character", "world", "thread", "arc", "voice", "state"):
        owner = meta.get("character") if kind in ("arc", "voice", "state") else None
        db.execute("INSERT INTO entities VALUES(?,?,?,?,?)",
                   (slug(owner or meta.get("id") or stem), kind, meta.get("name") or stem,
                    meta.get("aliases", "").strip("[]"), rel))
    rows = [(s["heading"], s["start"], s["end"], s["body"]) for s in sections(text)]
    if kind == "log":  # beats are addressable units
        rows += [(b, 0, 0, v) for b, v in parse_log(text)["beats"].items()]
    for h, a, b, body in rows:
        if not body:
            continue
        db.execute("INSERT INTO sections VALUES(?,?,?,?,?)", (rel, h, a, b, len(body)))
        if a:
            db.execute("INSERT INTO fts VALUES(?,?,?,?)", (rel, h or stem, body, kind))


# --- lookup ---------------------------------------------------------------------------------

def entities(P, *kinds) -> list[dict]:
    rows = P.once("entities", lambda: [
        dict(id=r[0], kind=r[1], name=r[2], aliases=[a.strip() for a in r[3].split(",") if a.strip()],
             path=r[4]) for r in P.db.execute("SELECT * FROM entities ORDER BY path")])
    return [e for e in rows if not kinds or e["kind"] in kinds]


def entity(P, ref: str, *kinds) -> dict | None:
    """Resolve an ID, name or alias, exactly. IDs win over names, names over aliases."""
    want = slug(ref)
    pool = entities(P, *(kinds or REF_KINDS))
    for test in (lambda e: e["id"] == want, lambda e: slug(e["name"]) == want,
                 lambda e: want in map(slug, e["aliases"])):
        hit = next((e for e in pool if test(e)), None)
        if hit:
            return hit
    return None


def char_id(P, ref: str) -> str:
    """Canonical character ID; falls back to the slug so undeclared characters stay traceable."""
    e = entity(P, ref, "character")
    return e["id"] if e else slug(ref)


def files(P, kind: str) -> list[str]:
    return [r[0] for r in P.db.execute("SELECT path FROM files WHERE kind=? ORDER BY path", (kind,))]


def locate(P, ref: str) -> tuple[str, str | None]:
    """Turn a reference into (relative path, heading or None).

    Accepts S12, prose:S12, prep:S12, summary:S12, entity IDs/names/aliases, voice:ID, arc:ID,
    state:ID, or a path; each optionally followed by #Heading (or a beat name for a scene)."""
    from indexing import outline
    base, _, head = ref.partition("#")
    base, head = base.strip(), head.strip() or None
    prefix, sep, rest = base.partition(":")
    if re.fullmatch(r"[sS]?\d+", base):
        prefix, sep, rest = "log", ":", base
    if sep and prefix in ("log", "prose", "prep", "summary"):
        return outline.scene_path(P, scene_id(rest), prefix), head
    if sep and prefix in ("voice", "arc", "state", "character", "world", "thread"):
        want = char_id(P, rest) if prefix in ("voice", "arc", "state") else rest
        e = entity(P, want, prefix)
        if not e:
            raise Refused(f"No {prefix} document for '{rest}'")
        return e["path"], head
    if "/" in base:
        for cand in (base, base + ".md"):
            rel = P.rel(cand)
            if P.path(rel).is_file():
                return rel, head
    e = entity(P, base)
    if e:
        return e["path"], head
    raise Refused(f"Nothing matches '{ref}'. Try: find \"{base}\"")


def get(P, ref: str) -> tuple[str, str]:
    """Return (canonical ref, text) for one section or document."""
    rel, head = locate(P, ref)
    text = P.text(rel)
    if text is None:
        raise Refused(f"{rel} does not exist")
    if not head:
        return rel, content(text)
    body = None
    if kind_of(rel) == "log":
        body = {k.lower(): v for k, v in parse_log(text)["beats"].items()}.get(head.lower())
    if body is None:
        body = subtree(text, head)
    if body is None:
        have = [s["heading"] for s in sections(text) if s["level"] > 1]
        raise Refused(f"{rel} has no section '{head}'. Sections: {', '.join(have) or 'none'}")
    return f"{rel}#{head}", clean(body)


def find(P, query: str, kind: str | None = None, limit: int = 8) -> list[dict]:
    words = re.findall(r"\w+", query)
    if not words:
        raise Refused("Empty query")
    sql = ("SELECT path, heading, kind, snippet(fts,2,'','','…',14), bm25(fts,0,4.0,1.0), length(body)"
           " FROM fts WHERE fts MATCH ?" + (" AND kind=?" if kind else "") + " ORDER BY 5 LIMIT 60")
    rows = []
    for joiner in (" ", " OR "):  # all words, then any word
        args = [joiner.join(f'"{w}"' for w in words)] + ([kind] if kind else [])
        rows = P.db.execute(sql, args).fetchall()
        if rows:
            break
    # Authority breaks near-ties rather than overriding relevance.
    rows.sort(key=lambda r: r[4] + 0.3 * AUTHORITY.get(r[2], 5))
    return [dict(ref=f"{r[0]}#{r[1]}", kind=r[2], snippet=" ".join(r[3].split()), chars=r[5])
            for r in rows[:limit]]
