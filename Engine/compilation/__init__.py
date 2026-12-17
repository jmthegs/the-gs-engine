"""Deterministic manuscript compilation in Master Scene Outline order. No LLM involved."""
from __future__ import annotations

import re

from core import Refused, safe_name, strip_comments
from dependencies import stale
from indexing import outline
from validation import novel_title


def compile_manuscript(P, part: str | None = None, titles: bool = False) -> dict:
    scenes = outline.scenes(P)
    if part:
        wanted = part if part.lower().startswith("part") else f"Part {part}"
        scenes = [s for s in scenes if s["part"].lower() == wanted.lower()]
        if not scenes:
            raise Refused(f"No scenes in '{wanted}'")
    title = novel_title(P)
    out, missing, done = [f"# {title}"], [], []
    cur_part = cur_chapter = None
    words, fresh = 0, True
    for s in scenes:
        text = P.text(outline.scene_path(P, s["id"], "prose"))
        body = re.sub(r"\A\s*#\s+[^\n]*\n?", "", strip_comments(text)).strip() if text else ""
        if not body:
            missing.append(s["id"])
            continue
        if s["part"] != cur_part:
            out.append(f"## {s['part']}")
            cur_part, cur_chapter, fresh = s["part"], None, True
        if s["chapter"] and s["chapter"] != cur_chapter:
            out.append(f"### {s['chapter']}")
            cur_chapter, fresh = s["chapter"], True
        if titles:
            out.append(f"#### {s['title']}")
        elif not fresh:
            out.append("* * *")
        out.append(body)
        fresh = False
        words += len(re.findall(r"\b[\w’'-]+\b", body))
        done.append(s["id"])
    if not done:
        raise Refused("No manuscript scenes to compile")
    rel = f"Exports/{safe_name(title)}{f' - {cur_part}' if part else ''}.md"
    P.write(rel, "\n\n".join(out))
    st = stale(P)
    flagged = sorted(k[6:] for d in st.values() for k in d if k.startswith("prose:") and k[6:] in done)
    return dict(path=rel, scenes=len(done), words=words, missing=missing, potentially_stale=flagged)
