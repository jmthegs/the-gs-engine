"""Local retrieval statistics, actual-usage reader and benchmarks. Nothing leaves this machine."""
from __future__ import annotations

import json
import re
import time
from collections import Counter
from pathlib import Path

from core import CONTENT_DIRS, Refused, est, kind_of


def _log(P) -> list[dict]:
    p = P.root / ".engine" / "metrics.jsonl"
    return [json.loads(l) for l in p.read_text("utf-8").splitlines() if l] if p.is_file() else []


def stats(P) -> dict:
    rows = _log(P)
    tot = Counter()
    by = {}
    for r in rows:
        tot.update({k: v for k, v in r.items() if isinstance(v, int)})
        b = by.setdefault(r["cmd"].split()[0], [0, 0])
        b[0] += 1
        b[1] += r.get("est_tokens", 0)
    looks = tot["hit"] + tot["miss"]
    return dict(since=rows[0]["ts"] if rows else None, files_retrieved=tot["files"],
                sections_retrieved=tot["sections"], chars_returned=tot["chars"],
                est_tokens_returned=tot["est_tokens"], duplicate_chars_removed=tot["dedup_chars"],
                cache_hits=tot["hit"], cache_misses=tot["miss"],
                cache_hit_rate=round(tot["hit"] / looks, 2) if looks else None,
                validations_run=tot["validations"], validations_skipped=tot["validations_cached"],
                stale_flags=tot["stale"],
                by_command={k: f"{n} calls, ~{t} est. tokens" for k, (n, t) in sorted(by.items())})


def inefficiencies(P) -> dict:
    """Evidence for the optimise-context skill. Interpretation is left to judgement."""
    from context import footprint
    rows = _log(P)
    repeats = Counter(r["cmd"] for r in rows if r.get("est_tokens", 0) > 300)
    store = P.root / ".engine" / "packs"
    packs = [json.loads(p.read_text("utf-8"))["pack"] for p in store.glob("*.json")] if store.is_dir() else []
    over = [f"{p['task']} {p['target'] or ''}: ~{p['est_tokens']}/{p['budget']}" for p in packs if p["over"]]
    omitted = Counter(o.split(" ~")[0] for p in packs for o in p["omitted"])
    missing = Counter(m for p in packs for m in p["missing"])
    load = Counter()
    for p in packs:
        for i in p["items"]:
            load[i["ref"]] += est(i["text"])
    return dict(largest_sections=[f"{r} ~{n}t" for r, n in footprint(P)],
                repeated_retrievals=[f"{c} x{n}" for c, n in repeats.most_common(6) if n > 2],
                packs_over_budget=over, most_omitted=[f"{r} x{n}" for r, n in omitted.most_common(6)],
                most_missing=[f"{m} x{n}" for m, n in missing.most_common(6)],
                heaviest_pack_sources=[f"{r} ~{n}t across recent packs" for r, n in load.most_common(6)])


# --- actual usage, read from Claude Code's own local transcripts ----------------------------

def transcripts(P) -> list[Path]:
    """Undocumented internal format: may change between Claude Code versions."""
    folder = Path.home() / ".claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(P.root))
    if not folder.is_dir():  # drive-letter case varies on Windows
        base = folder.parent
        folder = next((d for d in base.iterdir() if d.name.lower() == folder.name.lower()),
                      folder) if base.is_dir() else folder
    return sorted(folder.rglob("*.jsonl"), key=lambda p: p.stat().st_mtime) if folder.is_dir() else []


def usage(P, latest=True) -> dict:
    """Sum token counts only; message text is never retained or printed."""
    paths = transcripts(P)
    if not paths:
        return dict(available=False, note="No local transcripts found. Use /usage or /context in Claude Code.")
    if latest:
        main = [p for p in paths if "subagents" not in p.parts]
        session = (main or paths)[-1].stem
        paths = [p for p in paths if session in str(p)]
    seen = {}
    for p in paths:
        with p.open(encoding="utf-8", errors="replace") as f:
            for line in f:
                if '"usage"' not in line:
                    continue
                try:
                    row = json.loads(line)
                    msg = row["message"]
                    seen[msg["id"]] = msg["usage"]  # repeated rows per message: the last is complete
                except (ValueError, KeyError, TypeError):
                    continue
    keys = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")
    return dict(available=True, scope="latest session" if latest else "all sessions here",
                requests=len(seen), **{k: sum(int(u.get(k) or 0) for u in seen.values()) for k in keys})


def mark(P, action: str, label: str) -> dict:
    """Bracket real work (e.g. a Standard revision) and report actual token deltas."""
    p = P.root / ".engine" / "bench.json"
    data = json.loads(p.read_text("utf-8")) if p.is_file() else {"open": {}, "runs": []}
    now = usage(P)
    if not now["available"]:
        raise Refused(now["note"])
    if action == "start":
        data["open"][label] = now
        result = dict(started=label)
    elif label not in data["open"]:
        raise Refused(f"No open measurement '{label}'")
    else:
        was = data["open"].pop(label)
        result = {k: now[k] - was[k] for k in now if isinstance(now[k], int) and not isinstance(now[k], bool)}
        if any(v < 0 for v in result.values()):
            raise Refused("The session changed between start and stop; measurement discarded")
        result = dict(label=label, date=time.strftime("%Y-%m-%d"), **result)
        data["runs"].append(result)
    p.parent.mkdir(exist_ok=True)
    p.write_text(json.dumps(data, indent=1), "utf-8")
    return result


def measured_runs(P) -> list[dict]:
    p = P.root / ".engine" / "bench.json"
    return json.loads(p.read_text("utf-8"))["runs"] if p.is_file() else []


# --- benchmark ------------------------------------------------------------------------------

def bench(P, sid: str, skills_root: Path) -> list[tuple[str, int, str]]:
    """Context loaded per approach, in ESTIMATED tokens. Excludes generation and thinking."""
    from context import build, passage, render
    from indexing import outline
    everything = scene_related = 0
    for top in CONTENT_DIRS:
        for f in (P.root / top).rglob("*.md"):
            k = kind_of(P.rel(f))
            if k:
                n = est(f.read_text("utf-8-sig"))
                everything += n
                scene_related += n if k not in ("prose", "log", "prep", "summary", "proposal") else 0
    sel = build(P, "prose", sid)
    selective = est(render(P, sel))
    cached = est(render(P, build(P, "prose", sid), since=sel["id"]))
    rows = [("1 unrestricted: every project document", everything, "file sizes"),
            ("1b directories only (no manuscripts/logs)", scene_related, "file sizes"),
            ("2 selective: pack prose", selective, "printed output"),
            ("3 cached: same pack with --since", cached, "printed output")]
    skill = skills_root / ".claude" / "skills"
    ins = lambda *names: sum(est((skill / n).read_text("utf-8")) for n in names if (skill / n).is_file())
    rel = outline.scene_path(P, sid, "prose")
    if P.text(rel) is None or not skill.is_dir():
        return rows
    prose = est(P.text(rel))
    base = ins("revise-scene-prose/SKILL.md")
    pack = est(render(P, build(P, "prose-revise", sid)))
    rows.append(("4 standard revision", base + ins("revise-scene-prose/references/consolidated-pass.md")
                 + pack + prose, "instructions + pack + one read of the scene"))
    rows.append(("5 deep revision", base + ins("revise-scene-prose/references/deep-passes.md",
                                               "write-scene-prose/references/craft.md") + pack + 6 * prose,
                 "as above with craft reference; assumes one re-read per pass (6)"))
    hit = passage(P, sid, para=-1)[0]
    lines = P.text(rel).split("\n")[hit["read_from"] - 1:hit["read_to"]]
    rows.append(("6 surgical revision", base + est(render(P, build(P, "surgical", sid, para=-1)))
                 + est("\n".join(lines)), "instructions + surgical pack + passage"))
    return rows

