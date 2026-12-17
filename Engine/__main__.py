"""Novel engine command line.  Usage: python Engine <command> [...]   (python Engine -h)"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import compilation  # noqa: E402
import context  # noqa: E402
import dependencies as deps  # noqa: E402
import indexing  # noqa: E402
import memory  # noqa: E402
import monitoring  # noqa: E402
import validation  # noqa: E402
from core import CONTENT_DIRS, Project, Refused, est, scene_id, set_meta  # noqa: E402
from dependencies import guard  # noqa: E402
from indexing import outline  # noqa: E402
from memory import states  # noqa: E402

FOLDERS = ["Storyline/Character Arcs", "Storyline/Plot Threads", "Characters",
           *(f"Worldbuilding/{d}" for d in ("Locations", "Cultures", "History", "Magic", "Politics",
                                            "Religions")),
           "Logic Logs/Part 1", "Manuscripts/Part 1", "Style/Voice Profiles",
           *(f"Memory/{d}" for d in ("Scene States", "Character States", "Scene Summaries",
                                     "Context Packs", "Timeline")),
           "Proposals", "Exports"]


def stdin_body(a) -> str:
    if getattr(a, "file", None):
        return Path(a.file).read_text("utf-8-sig").replace("\r\n", "\n")
    if sys.stdin is None or sys.stdin.isatty():
        raise Refused("Provide the text on stdin (Bash heredoc) or with --file")
    return sys.stdin.read().lstrip("\ufeff").replace("\r\n", "\n")


def count(P, text: str, files=1, sections=1) -> str:
    P.metric["chars"] += len(text)
    P.metric["files"] += files
    P.metric["sections"] += sections
    return text


def show(findings) -> str:
    order = {"error": 0, "warn": 1, "note": 2}
    rows = sorted(findings, key=lambda f: order[f["level"]])
    head = ", ".join(f"{sum(f['level'] == k for f in rows)} {k}" for k in order)
    return "\n".join([head if rows else "ok", *(f"{f['level'].upper()} {f['where']}: {f['msg']}" for f in rows)])


# Each command returns (data, text) or (data, text, exit_code).

def c_init(P, a):
    """Create missing structure from templates. Never overwrites an existing document."""
    dest = Path(a.dest).resolve() if a.dest else P.root
    if dest != P.root:
        if dest.exists() and any(dest.iterdir()):
            raise Refused(f"{dest} is not empty")
        skip = shutil.ignore_patterns("__pycache__")
        shutil.copytree(HERE, dest / "Engine", ignore=skip)
        src = HERE.parent
        if (src / ".claude" / "skills").is_dir():
            shutil.copytree(src / ".claude" / "skills", dest / ".claude" / "skills", ignore=skip)
        for f in ("CLAUDE.md", "README.md", ".gitignore", ".gitattributes", ".claude/settings.json"):
            if (src / f).is_file():
                (dest / f).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src / f, dest / f)
        P = Project(dest)
    made = []
    for d in FOLDERS:
        p = P.path(d)
        p.mkdir(parents=True, exist_ok=True)
        if not any(p.iterdir()):
            (p / ".gitkeep").touch()
    seeds = HERE / "templates" / "project"
    for t in sorted(seeds.rglob("*.md")):
        rel = t.relative_to(seeds).as_posix()
        if not P.path(rel).exists():
            P.write(rel, t.read_text("utf-8"))
            made.append(rel)
    if a.title:
        rel = "Story Foundations/Story Premise.md"
        P.write(rel, set_meta(P.text(rel), title=a.title))
    return dict(root=str(P.root), created=made), f"{P.root}: {len(made)} documents created, existing kept"


def c_status(P, a):
    ss = outline.scenes(P)
    tally = lambda what: {st: n for st in ("approved", "changed", "draft", "final", "recorded", "edited",
                                           "unrecorded")
                          if (n := sum(deps.status(P, f"{what}:{s['id']}") == st for s in ss))}
    st = deps.stale(P)
    d = dict(title=validation.novel_title(P), foundations=validation.foundations(P),
             characters=len(indexing.entities(P, "character")), scenes=len(ss), logs=tally("log"),
             manuscripts=tally("prose"), open_threads=sum(t["status"] == "open" for t in memory.threads(P)),
             pending_proposals=len(memory.proposals(P)), potentially_stale=len(st["direct"]))
    return d, "\n".join(f"{k}: {', '.join(f'{x} {y}' for x, y in v.items()) or 'none'}" if isinstance(v, dict)
                        else f"{k}: {v}" for k, v in d.items())


def c_index(P, a):
    r = indexing.rebuild(P) if a.rebuild else a.refreshed
    return r, f"{r['files']} files indexed, {r['updated']} updated, {r['removed']} removed"


def scene_row(P, s) -> dict:
    n = outline.neighbours(P, s["id"]) if s["status"].lower() != "cut" else {}
    return dict(id=s["id"], title=s["title"], part=s["part"], position=s["pos"], pov=s["pov"],
                location=s["location"], day=s["day"], time=s["time"], cast=s["cast"],
                log=outline.scene_path(P, s["id"], "log"), log_status=deps.status(P, f"log:{s['id']}"),
                prep=outline.scene_path(P, s["id"], "prep"), prep_status=deps.status(P, f"prep:{s['id']}"),
                prose=outline.scene_path(P, s["id"], "prose"),
                prose_status=deps.status(P, f"prose:{s['id']}"),
                **{k: v["id"] if v else None for k, v in n.items()})


def kv(d: dict) -> str:
    return "\n".join(f"{k}: {', '.join(v) if isinstance(v, list) else v}" for k, v in d.items()
                     if v not in (None, "", []))


def c_scene(P, a):
    if a.action == "list":
        rows = [dict(id=s["id"], title=s["title"], part=s["part"], pov=s["pov"],
                     log=deps.status(P, f"log:{s['id']}"), prose=deps.status(P, f"prose:{s['id']}"))
                for s in outline.scenes(P)]
        return rows, "\n".join(" | ".join(str(x) for x in r.values()) for r in rows) or "no scenes"
    if not a.ref:
        raise Refused(f"scene {a.action} needs a {'title' if a.action == 'new' else 'scene ID'}")
    if a.action == "new":
        parts = [s["part"] for s in outline.scenes(P, True)]
        part = a.part or (parts[-1] if parts else "1")  # default: the part being worked on
        s = outline.create(P, a.ref, f"Part {part}" if part.isdigit() else part, a.after, a.before,
                           a.purpose or "", pov=a.pov, location=a.location, day=a.day,
                           time=a.time, cast=a.cast, threads=a.threads, canon=a.canon)
    elif a.action == "move":
        if not (a.title or a.part or a.after or a.before):
            raise Refused("scene move needs --title, --part, --after or --before")
        part = f"Part {a.part}" if a.part and a.part.isdigit() else a.part
        s = outline.relocate(P, a.ref, a.title, part, a.after, a.before)
    else:
        s = outline.scene(P, a.ref)
    d = scene_row(P, s)
    return d, kv(d)


def c_get(P, a):
    out = []
    for r in a.refs:
        ref, text = indexing.get(P, r)
        st = deps.file_status(P, ref.split("#")[0])
        out.append(dict(ref=ref, status=st, text=text))
    text = "\n\n".join(f"<{o['ref']}{' | ' + o['status'] if o['status'] else ''}>\n{o['text'] or '(empty)'}"
                       for o in out)
    return out, count(P, text, len(out), len(out))


def c_find(P, a):
    rows = indexing.find(P, " ".join(a.query), a.kind, a.limit)
    for r in rows:
        r["status"] = deps.file_status(P, r["ref"].split("#")[0])
    text = "\n".join(f"{r['ref']} [{r['kind']}{' ' + r['status'] if r['status'] else ''} ~{est(r['chars'])}t] "
                     f"{r['snippet']}" for r in rows) or "no matches"
    return rows, count(P, text, 0, len(rows))


def c_pack(P, a):
    p = context.build(P, a.task, a.target, a.budget, a.match, a.para, a.to)
    text = context.render(P, p, a.since, a.stat)
    if not p["items"] and not p["missing"]:
        text += "\n(no content yet)"
    if len(text) <= context.INLINE_LIMIT:
        P.metric["chars"] += len(text)
    return p, text


def c_chain(P, a):
    t = context.chain(P, a.first, a.last)
    return t, count(P, t, 0, 1)


def c_passage(P, a):
    rows = context.passage(P, a.scene, a.match, a.para)
    return rows, "\n".join(f"{r['path']} line {r['line']} (paragraph {r['para']}): {r['starts']}…" for r in rows)


def c_check(P, a):
    f = validation.run(P, a.scope, a.target, a.force)
    return f, show(f), int(any(x["level"] == "error" for x in f))


def c_stale(P, a):
    st = deps.stale(P)
    by: dict[str, list] = {}
    for k, why in st["direct"].items():
        for w in why:
            by.setdefault(w, []).append(k)
    rows = [f"{w} changed -> {', '.join(sorted(k))}" for w, k in sorted(by.items())]
    if st["indirect"]:
        rows.append(f"further downstream: {', '.join(sorted(st['indirect']))}")
    return st, "\n".join(rows) or "nothing stale"


def c_approve(P, a):
    done = deps.approve(P, a.ref, a.note)
    return done, f"approved: {', '.join(done)}"


def c_record(P, a):
    done = deps.record_prose(P, a.scene, a.note, a.final)
    return done, f"{'final' if a.final else 'recorded'}: {', '.join(done)}"


def c_state(P, a):
    if a.set:
        rel = states.record(P, a.set, a.who, stdin_body(a))
        return dict(path=rel), f"state recorded in {rel}"
    e = indexing.entity(P, a.who, "character") or indexing.entity(P, a.who, "state")
    if not e:
        raise Refused(f"No character '{a.who}'")
    st = states.fold(P, e["id"], a.at or a.after, bool(a.after))
    only = set(a.only.split(",")) if a.only else None
    text = states.render(st, only)
    data = [dict(category=c, key=k, value=v, scene=s) for (c, k), (v, s) in st.items() if not only or c in only]
    return data, count(P, text or "no recorded state")


def c_knows(P, a):
    rows = states.who_knows(P, a.key)
    return rows, count(P, "\n".join(rows) or f"nobody has an entry keyed [{a.key}]")


def c_threads(P, a):
    if a.move:
        ref, sid, move = a.move
        rel = memory.move_thread(P, ref, sid, move, a.text or "")
        return dict(path=rel), f"{move} recorded in {rel}"
    rows = [t for t in memory.threads(P, a.at) if a.all or t["status"] not in ("resolved", "abandoned")]
    return rows, "\n".join(f"{t['id']} [{t['status']}] {t['last'] or 'no movement yet'} | planned in: "
                           f"{', '.join(t['scenes']) or '-'}" for t in rows) or "no unresolved threads"


def c_timeline(P, a):
    rows = memory.timeline(P)
    return rows, count(P, "\n".join(rows) or "no dated scenes or events")


def c_propose(P, a):
    r = memory.propose(P, a.title, a.target or "", scene_id(a.source) if a.source else "", stdin_body(a))
    return r, f"{r['id']} pending: {r['path']}"


def c_proposal(P, a):
    if a.action == "list":
        rows = memory.proposals(P, None if a.all else "pending")
        rows += [] if a.all else memory.proposals(P, "approved")
        return rows, "\n".join(f"{p['id']} [{p['status']}] {p['title']} | from {p['source'] or '-'} | for "
                               f"{p['target'] or '-'}" for p in rows) or "no open proposals"
    if not a.id:
        raise Refused(f"proposal {a.action} needs an ID")
    r = memory.decide(P, a.id, {"approve": "approved", "reject": "rejected", "applied": "applied"}[a.action],
                      a.note)
    tail = f"; now integrate it into {r['target'] or 'its target'}" if r["status"] == "approved" else ""
    return r, f"{r['id']} {r['status']}{tail}"


def c_compile(P, a):
    r = compilation.compile_manuscript(P, a.part, a.titles)
    return r, kv(r)


def c_history(P, a):
    rel = indexing.locate(P, a.ref)[0] if not P.path(a.ref).is_file() else P.rel(a.ref)
    if a.restore:
        guard.restore(P, rel, a.restore)
        return dict(restored=a.restore), f"{rel} restored; the replaced version was snapshotted"
    rows = guard.history(P, rel)
    return rows, "\n".join(rows[:20]) or f"no snapshots of {rel}"


def c_stats(P, a):
    d = monitoring.inefficiencies(P) if a.inefficiency else monitoring.stats(P)
    rows = []
    for k, v in d.items():
        if isinstance(v, list):
            rows.append(f"{k}: {'; '.join(v) or 'none'}")
        elif isinstance(v, dict):
            rows += [f"{k}:", *(f"  {x}: {y}" for x, y in v.items())]
        else:
            rows.append(f"{k}: {v}")
    return d, "\n".join(rows)


def c_usage(P, a):
    d = monitoring.usage(P, not a.all)
    return d, kv(d)


def c_bench(P, a):
    if a.start or a.stop:
        d = monitoring.mark(P, "start" if a.start else "stop", a.start or a.stop)
        return d, kv(d)
    if a.synthetic:
        import tempfile
        from tests.fixture import build_fixture
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            F = build_fixture(Path(tmp), a.synthetic)
            rows = monitoring.bench(F, f"S{a.synthetic // 2:02d}", HERE.parent)
            F.db.close()
        title = f"synthetic fixture, {a.synthetic} scenes"
    else:
        if not a.scene:
            raise Refused("bench needs a scene ID or --synthetic N")
        rows, title = monitoring.bench(P, a.scene, HERE.parent), a.scene
    base = rows[0][1] or 1
    text = [f"Context loaded, ESTIMATED tokens ({title}); excludes generated output and thinking"]
    text += [f"{n}: ~{v} ({v / base:.1%} of 1) [{how}]" for n, v, how in rows]
    text += [f"measured (actual): {json.dumps(r)}" for r in monitoring.measured_runs(P)]
    return rows, "\n".join(text)


def c_template(P, a):
    p = HERE / "templates" / f"{a.name}.md"
    if not a.name or not p.is_file():
        names = sorted(x.stem for x in (HERE / "templates").glob("*.md"))
        return names, "templates: " + ", ".join(names)
    t = p.read_text("utf-8")
    return t, t


def parser():
    ap = argparse.ArgumentParser(prog="python Engine", description="Local novel engine")
    ap.add_argument("--root", help="project folder (default: the folder containing Engine)")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    sub = ap.add_subparsers(dest="cmd", required=True, metavar="command")

    def cmd(name, fn, help):
        p = sub.add_parser(name, help=help)
        p.set_defaults(fn=fn)
        return p

    p = cmd("init", c_init, "create missing project structure (--dest: a new novel elsewhere)")
    p.add_argument("--title"), p.add_argument("--dest")
    cmd("status", c_status, "one-screen project overview")
    p = cmd("index", c_index, "refresh or --rebuild the derived index")
    p.add_argument("--rebuild", action="store_true")
    p = cmd("scene", c_scene, "list | show S12 | new TITLE | move S12 (also renames with --title)")
    p.add_argument("action", choices=["list", "show", "new", "move"])
    p.add_argument("ref", nargs="?")
    for f in ("part", "after", "before", "pov", "location", "day", "time", "cast", "threads", "canon",
              "purpose", "title"):
        p.add_argument(f"--{f}")
    p = cmd("get", c_get, "print exact sections: mara#Fear, S12#Realization, voice:mara, path#Heading")
    p.add_argument("refs", nargs="+")
    p = cmd("find", c_find, "full-text search returning references and snippets")
    p.add_argument("query", nargs="+"), p.add_argument("--kind"), p.add_argument("--limit", type=int, default=8)
    p = cmd("pack", c_pack, "context pack: " + " | ".join(context.BUDGETS))
    p.add_argument("task", choices=list(context.BUDGETS)), p.add_argument("target", nargs="?")
    p.add_argument("--to", help="last scene of an audit range")
    p.add_argument("--budget", type=int), p.add_argument("--since", help="earlier pack id: print only changes")
    p.add_argument("--match"), p.add_argument("--para", type=int)
    p.add_argument("--stat", action="store_true", help="manifest only")
    p = cmd("chain", c_chain, "Realization -> Double Down pairs across a scene range")
    p.add_argument("first"), p.add_argument("last", nargs="?")
    p = cmd("passage", c_passage, "locate a manuscript passage by words or paragraph number")
    p.add_argument("scene"), p.add_argument("--match"), p.add_argument("--para", type=int)
    p = cmd("check", c_check, "structural validation; unchanged files are skipped")
    p.add_argument("scope", nargs="?", default="all",
                   choices=["all", "log", "prose", "files", "deps", "timeline", "state"])
    p.add_argument("target", nargs="?"), p.add_argument("--force", action="store_true")
    cmd("stale", c_stale, "downstream work whose upstream sources changed")
    p = cmd("approve", c_approve, "record the AUTHOR's approval of S12 (log + prep) or a canon document")
    p.add_argument("ref"), p.add_argument("--note", required=True, help="the author's words")
    p = cmd("record", c_record, "record S12 manuscript against its current upstream sources")
    p.add_argument("scene"), p.add_argument("--note", default="drafted"), p.add_argument("--final", action="store_true")
    p = cmd("state", c_state, "character state; --set S12 replaces that scene's changes from stdin")
    p.add_argument("who")
    p.add_argument("--at", help="entering this scene"), p.add_argument("--after", help="leaving this scene")
    p.add_argument("--only", help="comma-separated categories"), p.add_argument("--set"), p.add_argument("--file")
    p = cmd("knows", c_knows, "who knows, believes, suspects or is ignorant of a keyed fact")
    p.add_argument("key")
    p = cmd("threads", c_threads, "unresolved plot threads; --move ID S12 advances --text ...")
    p.add_argument("--all", action="store_true"), p.add_argument("--at")
    p.add_argument("--move", nargs=3, metavar=("THREAD", "SCENE", "MOVEMENT")), p.add_argument("--text")
    cmd("timeline", c_timeline, "scenes and off-page events in story order")
    p = cmd("propose", c_propose, "record a proposal (body on stdin)")
    p.add_argument("title"), p.add_argument("--target"), p.add_argument("--source"), p.add_argument("--file")
    p = cmd("proposal", c_proposal, "list | approve P001 | reject P001 | applied P001")
    p.add_argument("action", choices=["list", "approve", "reject", "applied"]), p.add_argument("id", nargs="?")
    p.add_argument("--note", default=""), p.add_argument("--all", action="store_true")
    p = cmd("compile", c_compile, "build Exports/<title>.md in outline order")
    p.add_argument("--part"), p.add_argument("--titles", action="store_true")
    p = cmd("history", c_history, "snapshots of a document; --restore NAME")
    p.add_argument("ref"), p.add_argument("--restore")
    p = cmd("stats", c_stats, "retrieval statistics; --inefficiency for optimisation evidence")
    p.add_argument("--inefficiency", action="store_true")
    p = cmd("usage", c_usage, "actual token counts from local Claude Code transcripts")
    p.add_argument("--all", action="store_true")
    p = cmd("bench", c_bench, "compare retrieval and revision context; --start/--stop LABEL measures real use")
    p.add_argument("scene", nargs="?"), p.add_argument("--synthetic", type=int, metavar="SCENES")
    p.add_argument("--start", metavar="LABEL"), p.add_argument("--stop", metavar="LABEL")
    p = cmd("template", c_template, "print a document template")
    p.add_argument("name", nargs="?")
    cmd("guard", lambda P, a: guard.run(P), "PreToolUse hook (called by Claude Code)")
    return ap


def main(argv=None) -> int:
    for s in (sys.stdout, sys.stderr, sys.stdin):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8")
    a = parser().parse_args(argv)
    P = Project(a.root or os.environ.get("NOVEL_ROOT") or HERE.parent)
    try:
        if a.cmd == "guard":
            return a.fn(P, a)
        if a.cmd not in ("init", "template"):
            if not any(P.path(d).is_dir() for d in CONTENT_DIRS):
                raise Refused(f"{P.root} is not a novel project. Run: python Engine init")
            a.refreshed = indexing.refresh(P)
        data, text, *code = a.fn(P, a)
        if a.json:
            print(json.dumps(data, ensure_ascii=False, separators=(",", ":")))
        else:
            print(text)
        words = [a.cmd] + [str(v) for k in ("task", "scope", "action", "target", "ref", "scene")
                           if (v := getattr(a, k, None))]
        if a.cmd not in ("stats", "bench", "init", "template"):
            P.log_metric(" ".join(words))
        return code[0] if code else 0
    except Refused as e:
        print(f"REFUSED: {e}")
        return 3
    finally:
        if P.db:
            P.db.close()


if __name__ == "__main__":
    sys.exit(main())
