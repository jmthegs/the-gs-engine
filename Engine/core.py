"""Shared primitives: project access, Markdown parsing, hashing, ledger, metrics."""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from pathlib import Path

CHARS_PER_TOKEN = 3.6  # ESTIMATE only. Real tokenisation differs by model and text.

BEATS = ["Background", "Double Down", "Scene Launch", "Belief", "Internal Goal",
         "Inciting Incident", "Ouch", "Escalation", "Mirror", "Breaking Point", "Realization"]
LOG_SECTIONS = ["Scene structure", "Emotional state", "Subjective thoughts",
                "Environment", "Gaps to develop"]

OUTLINE = "Logic Logs/Master Scene Outline.md"
LEDGER = "Memory/ledger.json"
CONVENTIONS = "Style/Prose Conventions.md"
GLOSSARY = "Worldbuilding/Glossary.md"
THIRD_RAIL = "Story Foundations/Third Rail.md"
RULES = "Story Foundations/Narrative Rules.md"
PREMISE = "Story Foundations/Story Premise.md"
THEMES = "Story Foundations/Themes.md"
STORYLINE = "Storyline/Master Storyline.md"

# Most specific prefix first.
KINDS = [
    (OUTLINE, "outline"), ("Story Foundations/", "foundation"),
    ("Storyline/Character Arcs/", "arc"), ("Storyline/Plot Threads/", "thread"),
    ("Storyline/", "storyline"), ("Characters/", "character"), ("Worldbuilding/", "world"),
    ("Logic Logs/", "log"), ("Manuscripts/", "prose"), ("Style/Voice Profiles/", "voice"),
    ("Style/", "style"), ("Memory/Scene States/", "prep"), ("Memory/Character States/", "state"),
    ("Memory/Scene Summaries/", "summary"), ("Memory/Timeline/", "timeline"),
    ("Proposals/", "proposal"),
]
CONTENT_DIRS = ["Story Foundations", "Storyline", "Characters", "Worldbuilding", "Logic Logs",
                "Manuscripts", "Style", "Memory", "Proposals"]
# Documents whose approval state matters as narrative authority.
CANON_KINDS = {"foundation", "storyline", "arc", "thread", "character", "world", "outline",
               "voice", "style"}
# Sections that accumulate running records and therefore do not alter a document's authority.
VOLATILE = {"movements"}


class Refused(Exception):
    """The engine declines because a narrative rule or precondition is not met."""


def est(x) -> int:
    n = x if isinstance(x, int) else len(x)
    return round(n / CHARS_PER_TOKEN)


def kind_of(rel: str) -> str | None:
    if rel.startswith("Memory/Context Packs/"):
        return None
    return next((k for p, k in KINDS if rel.startswith(p)), None)


def slug(s: str) -> str:
    return re.sub(r"[^\w]+", "-", s.strip().lower()).strip("-_")


def safe_name(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", s)).strip(" .")


def split_list(v: str) -> list[str]:
    return [x.strip() for x in re.split(r"[;,]", (v or "").strip().strip("[]")) if x.strip()]


def scene_id(raw: str) -> str:
    m = re.fullmatch(r"(?:scene\s*)?s?0*(\d+)", str(raw).strip(), re.I)
    if not m:
        raise Refused(f"'{raw}' is not a scene ID (expected S12 or 12)")
    return f"S{int(m.group(1)):02d}"


# --- Markdown -------------------------------------------------------------------------------

def frontmatter(text: str) -> tuple[dict, str]:
    m = re.match(r"---\n(.*?)\n---\n?", text, re.S)
    if not m:
        return {}, text
    meta = {}
    for line in m.group(1).split("\n"):
        k, sep, v = line.partition(":")
        if sep and not line.startswith((" ", "#")):
            meta[k.strip().lower()] = re.sub(r"\s+#.*$", "", v).strip().strip("\"'")
    return meta, text[m.end():]


def set_meta(text: str, **kv) -> str:
    m = re.match(r"---\n(.*?)\n---\n?", text, re.S)
    lines, rest = (m.group(1).split("\n"), text[m.end():]) if m else ([], text)
    for k, v in kv.items():
        hit = next((i for i, l in enumerate(lines) if l.lower().startswith(k.lower() + ":")), None)
        if hit is None:
            lines.append(f"{k}: {v}")
        else:
            lines[hit] = f"{k}: {v}"
    return "---\n" + "\n".join(lines) + "\n---\n" + rest


def blank(m) -> str:
    """Replacement that hides a match but preserves line numbers."""
    return "\n" * m.group(0).count("\n")


def strip_comments(text: str) -> str:
    return re.sub(r"<!--.*?-->", "", text, flags=re.S)


def clean(text: str) -> str:
    """Remove guidance comments and redundant whitespace; the canonical form for hashing/packs."""
    lines = [l.rstrip() for l in strip_comments(text).split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def sections(text: str) -> list[dict]:
    """Flat list of headings with their own body (excluding sub-headings). Lines are 1-based."""
    text = re.sub(r"\A---\n.*?\n---\n", blank, text, flags=re.S)
    text = re.sub(r"<!--.*?-->", blank, text, flags=re.S)
    out, fence, cur, i = [], False, {"level": 0, "heading": "", "start": 1, "lines": []}, 1
    for i, line in enumerate(text.split("\n"), 1):
        if line.startswith("```"):
            fence = not fence
        m = None if fence else re.match(r"(#{1,6})\s+(.*?)\s*$", line)
        if m:
            cur["end"] = i - 1
            out.append(cur)
            cur = {"level": len(m.group(1)), "heading": m.group(2), "start": i, "lines": []}
        else:
            cur["lines"].append(line)
    cur["end"] = i
    out.append(cur)
    for s in out:
        s["body"] = clean("\n".join(s.pop("lines")))
    return out


def subtree(text: str, heading: str) -> str | None:
    """A section's body including its sub-sections, or None when the heading does not exist."""
    secs, want = sections(text), heading.strip().lower()
    for i, s in enumerate(secs):
        if s["level"] and s["heading"].lower() == want:
            parts = [s["body"]]
            for t in secs[i + 1:]:
                if t["level"] <= s["level"]:
                    break
                if t["body"]:
                    parts.append(f"{'#' * t['level']} {t['heading']}\n{t['body']}")
            return "\n\n".join(p for p in parts if p)
    return None


def content(text: str, drop: set[str] = frozenset()) -> str:
    """Document body without frontmatter, title, comments, empty sections or dropped sections.

    A lone H1 is the document title and is dropped; several H1s (Logic Logs) are real sections."""
    secs, out, skip = sections(text), [], None
    titled = sum(s["level"] == 1 for s in secs) < 2
    for s in secs:
        if skip is not None and s["level"] > skip:
            continue
        skip = None
        if s["heading"].lower() in drop:
            skip = s["level"]
            continue
        if s["body"]:
            out.append((f"{'#' * s['level']} {s['heading']}\n" if s["level"] > titled else "") + s["body"])
    return "\n\n".join(out)


def sha(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:12]


def doc_sha(text: str) -> str:
    meta, _ = frontmatter(text)
    return sha(json.dumps(meta, sort_keys=True) + content(text, VOLATILE))


def parse_log(text: str) -> dict:
    """Parse a Scene Logic Log. Beats keep document order so that order can be validated."""
    body = strip_comments(frontmatter(text)[1])
    head = re.search(r"^##\s+(S\d+)\s*[—–-]+\s*(.+?)\s*$", body, re.M)
    region = re.split(r"^##\s+Movement\s*$", body, maxsplit=1, flags=re.M)[0]
    hits = list(re.finditer(r"^\*\*([^*\n]+?):?\*\*:?[ \t]*", region, re.M))
    beats, order = {}, []
    for i, m in enumerate(hits):
        end = hits[i + 1].start() if i + 1 < len(hits) else len(region)
        value = re.split(r"^#", region[m.end():end], maxsplit=1, flags=re.M)[0]
        name = m.group(1).strip()
        order.append(name)
        beats.setdefault(name, re.sub(r"\s+", " ", value).strip())
    return {"id": head.group(1) if head else None, "title": head.group(2) if head else None,
            "beats": beats, "order": order, "movement": subtree(body, "Movement") or "",
            "headings": [s["heading"] for s in sections(body) if s["level"] == 1]}


# --- Project --------------------------------------------------------------------------------

class Project:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.db = None
        self.reads: dict[str, str] = {}   # files consulted since last reset: path -> sha
        self._text: dict[str, str | None] = {}
        self._cache: dict = {}
        self.metric = dict.fromkeys(("files", "sections", "chars", "dedup_chars", "hit", "miss",
                                     "validations", "validations_cached", "stale"), 0)

    def path(self, rel: str) -> Path:
        return self.root / rel

    def rel(self, p) -> str:
        p = Path(p)
        full = Path(os.path.abspath(p if p.is_absolute() else self.root / p))
        try:
            return full.relative_to(self.root).as_posix()
        except ValueError:
            raise Refused(f"{p} is outside the project")

    def text(self, rel: str) -> str | None:
        if rel not in self._text:
            p = self.path(rel)
            self._text[rel] = (p.read_text("utf-8-sig").replace("\r\n", "\n")
                               if p.is_file() else None)
        t = self._text[rel]
        self.reads[rel] = sha(t) if t is not None else "missing"
        return t

    def write(self, rel: str, text: str):
        """Atomic write. Existing authoritative documents are snapshotted first."""
        p = self.path(rel)
        if kind_of(rel):
            self.snapshot(rel)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(text.rstrip("\n") + "\n", "utf-8", newline="\n")
        os.replace(tmp, p)
        self.invalidate()

    def invalidate(self):
        self._text.clear()
        self._cache.clear()

    def once(self, key, fn):
        if key not in self._cache:
            self._cache[key] = fn()
        return self._cache[key]

    def snapshot(self, rel: str) -> bool:
        """Keep a recoverable copy of a file's current version in .snapshots/ (never pruned)."""
        p = self.path(rel)
        if not p.is_file():
            return False
        data = p.read_bytes()
        digest = hashlib.sha1(data).hexdigest()[:8]
        folder = self.root / ".snapshots" / rel
        existing = sorted(folder.glob("*.md")) if folder.is_dir() else []
        if existing and existing[-1].stem.endswith(digest):
            return False
        folder.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S") + f"{time.time_ns() // 1_000_000 % 1000:03d}"
        (folder / f"{stamp}-{digest}.md").write_bytes(data)
        return True

    # The ledger is the authoritative record of approvals and the upstream versions behind them.
    @property
    def ledger(self) -> dict:
        def load():
            p = self.path(LEDGER)
            if not p.is_file():
                return {"version": 1, "entries": {}}
            try:
                return json.loads(p.read_text("utf-8"))
            except ValueError as e:
                raise Refused(f"{LEDGER} is not valid JSON ({e}). Restore it from git: "
                              "it records approvals and cannot be regenerated.")
        return self.once("ledger", load)

    def save_ledger(self):
        data = self.ledger
        data["entries"] = dict(sorted(data["entries"].items()))
        self.write(LEDGER, json.dumps(data, indent=1, ensure_ascii=False))

    def log_metric(self, cmd: str):
        m = {k: v for k, v in self.metric.items() if v}
        if not m:
            return
        p = self.root / ".engine" / "metrics.jsonl"
        p.parent.mkdir(exist_ok=True)
        m.update(ts=time.strftime("%Y-%m-%dT%H:%M:%S"), cmd=cmd)
        if "chars" in m:
            m["est_tokens"] = est(m["chars"])
        with p.open("a", encoding="utf-8") as f:
            f.write(json.dumps(m) + "\n")
