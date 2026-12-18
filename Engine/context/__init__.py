"""Context packs: compact, sourced, budgeted context for one task.

Critical items are never dropped. Lower-priority items that do not fit are listed by reference."""
from __future__ import annotations

import json
import re

from core import (CONVENTIONS, GLOSSARY, OUTLINE, PREMISE, RULES, STORYLINE, THEMES, THIRD_RAIL,
                  Refused, clean, content, est, parse_log, sha, subtree)
from dependencies import file_status, stale, status
from indexing import char_id, entities, entity, locate, outline
from memory import proposals, states, summary_text, threads
from validation import glossary

# Default budgets in ESTIMATED tokens.
BUDGETS = {"story": 6000, "character": 5000, "log": 6000, "log-revise": 6000, "prose": 7500,
           "prose-revise": 6000, "surgical": 1800, "audit": 7000}
CRITICAL, IMPORTANT, OPTIONAL = 0, 1, 2
INLINE_LIMIT = 27000  # characters; longer output would be truncated by the terminal tool
PACK_VERSION = 3

PSYCHE = ["Essentials", "Deep Desire", "Misbelief", "Origin of the Misbelief", "Fear",
          "Protective Behaviour", "Contradiction"]
CAST = ["Essentials", "Agenda", "Deep Desire", "Fear", "Protective Behaviour"]
CAST_STATE = {"status", "location", "emotion", "physical", "knows", "believes", "suspects",
              "ignorant", "relationship", "possesses", "promise", "debt", "conflict"}


class Builder:
    def __init__(self, P, task):
        self.P, self.task = P, task
        self.items, self.missing, self.warn, self.target = [], [], [], []

    def add(self, pri, label, ref, text, st=None):
        text = clean(text or "")
        if text:
            if st is None:
                st = file_status(self.P, ref.split("#")[0]) if "/" in ref else ""
            self.items.append(dict(pri=pri, label=label, ref=ref, text=text, status=st))
        return bool(text)

    def doc(self, pri, label, rel, need=False, only=None, drop=()):
        text = self.P.text(rel)
        if text is None:
            body = ""
        elif only:
            parts = [(h, subtree(text, h)) for h in only]
            body = "\n\n".join(f"### {h}\n{t}" for h, t in parts if t)
            gaps = [h for h, t in parts if not t]
            if body and need and gaps:
                self.missing.append(f"{rel}: {', '.join(gaps)}")
        else:
            body = content(text, {"movements", *drop})
        if not self.add(pri, label, rel, body) and need:
            self.missing.append(f"{label} ({rel})")

    # --- shared ingredients
    def characters(self, s, deep: bool):
        pov = entity(self.P, s["pov"], "character") if s["pov"] else None
        if not s["pov"]:
            self.missing.append(f"POV for {s['id']} in the outline")
        elif not pov:
            self.missing.append(f"character document for POV '{s['pov']}'")
        if pov and deep:
            self.doc(CRITICAL, f"POV foundations: {pov['name']}", pov["path"], True, PSYCHE)
            cast = {char_id(self.P, c) for c in s["cast"]}
            rows = [l for cid, l in _relations(self.P, pov["path"]) if cid in cast]
            self.add(IMPORTANT, "POV relationships with this cast", f"{pov['path']}#Relationships",
                     "\n".join(rows))
        for c in s["cast"]:
            e = entity(self.P, c, "character")
            if not e:
                self.missing.append(f"character document for '{c}'")
            elif not pov or e["id"] != pov["id"]:
                self.doc(IMPORTANT, f"Cast: {e['name']}", e["path"], False,
                         CAST if deep else ["Essentials", "Agenda"])
        return pov

    def voices(self, s, pov, need):
        if pov:
            v = entity(self.P, pov["id"], "voice")
            if v:
                self.doc(CRITICAL, f"POV voice: {pov['name']}", v["path"])
            elif need:
                self.missing.append(f"voice profile for POV {pov['name']}")
        for c in s["cast"]:
            cid = char_id(self.P, c)
            v = entity(self.P, cid, "voice")
            if v and not (pov and cid == pov["id"]):
                self.doc(IMPORTANT, f"Dialogue voice: {v['name']}", v["path"], False,
                         ["Dialogue voice"])

    def state(self, s, focus: str):
        for i, c in enumerate(dict.fromkeys(char_id(self.P, c) for c in [s["pov"], *s["cast"]] if c)):
            st = states.fold(self.P, c, s["id"])
            if not st:
                if i == 0 and outline.neighbours(self.P, s["id"])["prev_pov"]:
                    self.missing.append(f"recorded state for {c} entering {s['id']}")
                continue
            text, hidden = _trim_state(self.P, st, s, focus)
            e = entity(self.P, c, "state")
            self.add(CRITICAL if i == 0 else IMPORTANT, f"State entering {s['id']}: {c}",
                     e["path"], states.render(text, None if i == 0 else CAST_STATE))
            if hidden:
                self.warn.append(f"{hidden} older {c} state entries not shown: state {c} --at {s['id']}")

    def world(self, s, focus: str):
        shown = set()
        loc = entity(self.P, s["location"], "world") if s["location"] else None
        if loc:
            self.doc(IMPORTANT, f"Location: {loc['name']}", loc["path"])
            shown.add(loc["path"])
        elif s["location"]:
            self.missing.append(f"location document for '{s['location']}'")
        for r in s["canon"]:
            try:
                rel, head = locate(self.P, r)
            except Refused:
                self.missing.append(f"canon reference '{r}' does not resolve")
                continue
            if rel not in shown:
                self.doc(CRITICAL, f"Canon: {r}", rel, True, [head] if head else None)
                shown.add(rel)
        low = focus.lower()
        terms = [g["line"] for g in glossary(self.P) if _mentions(low, g["term"])]
        self.add(IMPORTANT, "Terminology in this scene", GLOSSARY, "\n".join(terms))
        for e in entities(self.P, "world"):
            if e["path"] not in shown and any(_mentions(low, n) for n in [e["name"], *e["aliases"]]):
                self.doc(OPTIONAL, f"Mentioned: {e['name']}", e["path"], False, ["Essentials"])

    def plot(self, s):
        for t in threads(self.P, s["id"]):
            if s["id"] in t["scenes"]:
                body = content(self.P.text(t["path"]), {"movements"})
                last = f"\nBefore this scene: {t['status']}; {t['last']}" if t["last"] else ""
                self.add(IMPORTANT, f"Thread: {t['name']}", t["path"], body + last)
                if t["status"] == "resolved":
                    self.warn.append(f"thread {t['id']} is already resolved before {s['id']}")

    def beat(self, pri, s, name, label):
        rel = outline.scene_path(self.P, s["id"], "log")
        text = self.P.text(rel)
        v = parse_log(text)["beats"].get(name) if text else None
        return self.add(pri, f"{label} ({s['id']}, POV {s['pov'] or '?'})", f"{rel}#{name}", v)

    def chain(self, s, forward=True):
        """The causal neighbours: what produced this scene, and what it must produce."""
        n = outline.neighbours(self.P, s["id"])
        pp, np = n["prev_pov"], n["next_pov"]
        if pp and not self.beat(CRITICAL, pp, "Realization", "Previous Realization"):
            self.missing.append(f"Realization of {pp['id']} (no Logic Log yet)")
        if not pp:
            self.warn.append(f"{s['id']} opens this POV's line: Double Down must arise from Background")
        if forward and np:
            self.beat(IMPORTANT, np, "Double Down", "Next Double Down")
        if n["prev"] and n["prev"] != pp:
            self.beat(OPTIONAL, n["prev"], "Realization", "Preceding scene, other POV: Realization")
        return n

    def summaries(self, s, count=3):
        before = [x for x in outline.scenes(self.P) if x["pos"] < s["pos"]][-count:]
        rows = [f"**{x['id']} {x['title']}:** {summary_text(self.P, x['id'])}"
                for x in before if summary_text(self.P, x["id"])]
        self.add(OPTIONAL, "Recent scene summaries", "Memory/Scene Summaries", "\n\n".join(rows))

    def scene_flags(self, s):
        key = {"log": "log", "log-revise": "log", "prose": "log", "prose-revise": "prose"}.get(self.task)
        st = stale(self.P)["direct"] if key else {}
        self.P.metric["stale"] = 0
        for k in dict.fromkeys(("log", key)) if key else ():
            why = st.get(f"{k}:{s['id']}")
            if why:
                self.warn.append(f"{k}:{s['id']} potentially stale; changed upstream: {', '.join(why)}")
        for p in proposals(self.P):
            if s["id"] in (p["source"], p["target"]):
                self.warn.append(f"pending proposal {p['id']} ({p['title']}) is NOT canon")


def _relations(P, path) -> list[tuple[str, str]]:
    """Relationship lines ('- **Name** ...') with the character each one is about."""
    body = subtree(P.text(path) or "", "Relationships") or ""
    return [(char_id(P, m.group(1).rstrip(":")), m.group(0))
            for m in re.finditer(r"^-\s+\*\*(.+?)\*\*.*$", body, re.M)]


def _mentions(low: str, name: str) -> bool:
    return len(name) > 2 and re.search(rf"\b{re.escape(name.lower())}(?:'?s)?\b", low) is not None


def _trim_state(P, st: dict, s: dict, focus: str, keep=24):
    """Keep all single-valued state; for long keyed lists keep recent or scene-relevant entries."""
    keyed = [k for k in st if k[1]]
    if len(keyed) <= keep:
        return st, 0
    recent = {x["id"] for x in outline.scenes(P) if s["pos"] - 5 <= x["pos"] < s["pos"]}
    words = set(re.findall(r"\w{4,}", focus.lower()))
    good = {k for k in keyed if st[k][1] in recent or k[0] in ("promise", "debt", "conflict")
            or words & set(re.findall(r"\w{4,}", (k[1] + " " + st[k][0]).lower()))}
    return {k: v for k, v in st.items() if not k[1] or k in good}, len(keyed) - len(good)


# --- tasks ----------------------------------------------------------------------------------

def _scene_focus(P, s) -> str:
    parts = [outline.entry_text(s)]
    for w in ("log", "prep"):
        parts.append(content(P.text(outline.scene_path(P, s["id"], w)) or ""))
    return "\n".join(parts)


def _outline_item(b, s, pri=CRITICAL, label="Outline entry"):
    b.add(pri, f"{label}: {s['id']} — {s['title']}", f"{OUTLINE}#{s['id']}", outline.entry_text(s),
          "")


def _log_pack(b, s, revise):
    P = b.P
    focus = _scene_focus(P, s)
    log, prep = outline.scene_path(P, s["id"], "log"), outline.scene_path(P, s["id"], "prep")
    b.target = [log, prep]
    _outline_item(b, s)
    b.doc(CRITICAL, "Third Rail", THIRD_RAIL, True)
    b.doc(IMPORTANT, "Narrative rules", RULES)
    n = b.chain(s)
    pov = b.characters(s, True)
    if pov:
        arc = entity(P, pov["id"], "arc")
        if arc:
            b.doc(IMPORTANT, f"Character arc: {pov['name']}", arc["path"])
        else:
            b.missing.append(f"character arc for {pov['name']}")
    b.state(s, focus)
    b.world(s, focus)
    b.plot(s)
    for k in ("prev", "next"):
        if n[k]:
            _outline_item(b, n[k], OPTIONAL, f"{k.title()} outline entry")
    if not revise:
        b.summaries(s)


def _prose_pack(b, s, revise):
    P = b.P
    st = status(P, f"log:{s['id']}")
    if st != "approved" and not (revise and st == "changed"):
        raise Refused(f"{s['id']} Logic Log is {st}. Prose needs an approved Logic Log.")
    if st == "changed":
        b.warn.append("Logic Log changed since approval; structural edits must wait for re-approval")
    b.target = [outline.scene_path(P, s["id"], "prose")]
    focus = _scene_focus(P, s)
    b.doc(CRITICAL, "Logic Log (authority for this scene)", outline.scene_path(P, s["id"], "log"), True)
    b.doc(CRITICAL, "Scene preparation", outline.scene_path(P, s["id"], "prep"), True)
    b.doc(CRITICAL, "Prose conventions", CONVENTIONS, True)
    n = b.chain(s)
    pov = b.characters(s, False)
    b.voices(s, pov, True)
    b.state(s, focus)
    b.world(s, focus)
    b.plot(s)
    for key, label, tail in (("prev", "Preceding prose (end)", True), ("next", "Following prose (start)", False)):
        if n[key]:
            rel = outline.scene_path(P, n[key]["id"], "prose")
            b.add(IMPORTANT if tail else OPTIONAL, label, rel,
                  _excerpt(content(P.text(rel) or ""), 220 if tail else 100, tail))


def _excerpt(text, words, tail):
    paras, out, n = text.split("\n\n"), [], 0
    for p in reversed(paras) if tail else paras:
        if out and n + len(p.split()) > words:
            break
        out.append(p)
        n += len(p.split())
    return "\n\n".join(reversed(out) if tail else out)


def passage(P, sid, match=None, para=None) -> list[dict]:
    """Locate a passage for surgical work: line numbers only, so the text is read just once."""
    rel = outline.scene_path(P, sid, "prose")
    text = P.text(rel)
    if text is None:
        raise Refused(f"{sid} has no manuscript")
    paras = [(i, l) for i, l in enumerate(text.split("\n"), 1) if l.strip() and not l.startswith("#")]
    if para is not None:
        idx = para - 1 if para > 0 else len(paras) + para
        if not 0 <= idx < len(paras):
            raise Refused(f"{sid} has {len(paras)} paragraphs")
        hits = [idx]
    else:
        norm = lambda x: " ".join(re.findall(r"\w+", x.lower()))
        want = norm(match or "")
        hits = [i for i, (_, l) in enumerate(paras) if want and want in norm(l)]
        if not hits:
            raise Refused(f"No paragraph in {sid} contains '{match}'")
    return [dict(path=rel, para=i + 1, line=paras[i][0],
                 read_from=paras[max(i - 1, 0)][0], read_to=paras[min(i + 1, len(paras) - 1)][0],
                 starts=" ".join(paras[i][1].split()[:8])) for i in hits]


def _surgical_pack(b, s, match, para):
    P = b.P
    st = status(P, f"log:{s['id']}")
    if st not in ("approved", "changed"):
        raise Refused(f"{s['id']} Logic Log is {st}. Prose needs an approved Logic Log.")
    if match is None and para is None:
        raise Refused("Surgical packs need --match \"words\" or --para N (negative counts from the end)")
    for h in passage(P, s["id"], match, para):
        b.target.append(f"{h['path']} lines {h['read_from']}-{h['read_to']} "
                        f"(target line {h['line']}: \"{h['starts']}…\")")
    for beat in ("Belief", "Realization"):
        b.beat(IMPORTANT, s, beat, beat)
    b.doc(IMPORTANT, "Prose conventions", CONVENTIONS)
    b.voices(s, entity(P, s["pov"], "character") if s["pov"] else None, False)


def _story_pack(b):
    P = b.P
    for rel, label in ((PREMISE, "Premise"), (THIRD_RAIL, "Third Rail"), (STORYLINE, "Master storyline")):
        b.doc(CRITICAL, label, rel, True)
    for rel, label in ((THEMES, "Themes"), (RULES, "Narrative rules")):
        b.doc(IMPORTANT, label, rel, True)
    for a in entities(P, "arc"):
        b.doc(IMPORTANT, f"Arc: {a['name']}", a["path"], False, ["Essentials"])
    for c in entities(P, "character"):
        b.doc(OPTIONAL, f"Character: {c['name']}", c["path"], False, ["Essentials"])
    rows = [f"- {t['id']} ({t['status']}): {t['last'] or t['name']}" for t in threads(P)
            if t["status"] != "resolved"]
    b.add(IMPORTANT, "Unresolved threads", "threads", "\n".join(rows))
    rows = [f"- {s['id']} {s['title']} | {s['part']} | {s['pov'] or '?'}" for s in outline.scenes(P)]
    b.add(OPTIONAL, "Scene list", OUTLINE, "\n".join(rows))


def _character_pack(b, who):
    P = b.P
    e = entity(P, who, "character")
    b.doc(CRITICAL, "Third Rail", THIRD_RAIL, True)
    b.doc(CRITICAL, "Premise", PREMISE, True)
    if not e:
        b.missing.append(f"character document for '{who}' (new character?)")
        b.add(IMPORTANT, "Existing characters", "Characters",
              "\n".join(f"- {c['id']}: {c['name']}" for c in entities(P, "character")))
        return
    b.target = [e["path"]]
    arc, voice = entity(P, e["id"], "arc"), entity(P, e["id"], "voice")
    for x, label in ((arc, "Character arc"), (voice, "Voice profile")):
        if x:
            b.doc(IMPORTANT, label, x["path"])
        else:
            b.missing.append(f"{label.lower()} for {e['name']}")
    st = states.fold(P, e["id"])
    if st:
        b.add(IMPORTANT, "Latest recorded state", entity(P, e["id"], "state")["path"], states.render(st))
    related = {cid for cid, _ in _relations(P, e["path"])}
    for c in entities(P, "character"):
        if c["id"] != e["id"] and c["id"] in related:
            b.doc(OPTIONAL, f"Related: {c['name']}", c["path"], False, ["Essentials", "Agenda"])


def _audit_pack(b, first, last):
    P = b.P
    ss = outline.scenes(P)
    a = outline.scene(P, first)["pos"] if first else 1
    z = outline.scene(P, last or first)["pos"] if first else 10 ** 6
    for s in (s for s in ss if a <= s["pos"] <= z):
        rel = outline.scene_path(P, s["id"], "log")
        text = P.text(rel)
        beats = parse_log(text)["beats"] if text else {}
        prev = outline.neighbours(P, s["id"])["prev_pov"]
        rows = [f"POV {s['pov'] or '?'} | Day {s['day'] or '?'} {s['time']} | {s['location'] or '?'} | "
                f"cast {', '.join(s['cast']) or '-'} | causal predecessor {prev['id'] if prev else 'none'}"]
        rows += [f"{k}: {beats[k]}" for k in ("Double Down", "Belief", "Inciting Incident", "Ouch",
                                              "Breaking Point", "Realization") if beats.get(k)]
        for e in entities(P, "state"):
            rows += [f"{e['id']} -> {c}{f'[{k}]' if k else ''}: {v}"
                     for c, k, v in states.blocks(P, e["id"])[0].get(s["id"], [])]
        b.add(CRITICAL, f"{s['id']} — {s['title']}", rel, "\n".join(rows))
        if not text:
            b.missing.append(f"Logic Log for {s['id']}")
    rows = [f"- {t['id']} ({t['status']}): {t['last'] or 'no movement yet'}; planned in "
            f"{', '.join(t['scenes']) or 'no scene'}" for t in threads(P) if t["status"] != "resolved"]
    b.add(IMPORTANT, "Unresolved threads", "threads", "\n".join(rows))
    if first:
        pov = outline.scene(P, first)["pov"]
        st = states.fold(P, char_id(P, pov), first) if pov else {}
        b.add(IMPORTANT, f"State entering {outline.scene(P, first)['id']}: {pov}", "state", states.render(st))


# --- assembly -------------------------------------------------------------------------------

def _dedupe(items) -> int:
    """Drop paragraphs already present in an earlier (more authoritative) item."""
    seen, saved = set(), 0
    for it in items:
        keep = []
        for p in it["text"].split("\n\n"):
            key = re.sub(r"\W+", " ", re.sub(r"^#+ .*$", "", p, flags=re.M).lower()).strip()
            if len(key) >= 40 and key in seen:
                saved += len(p)
                continue
            seen.add(key)
            keep.append(p)
        it["text"] = "\n\n".join(keep)
    return saved


def _fit(items, budget):
    """Keep every critical item; add the rest by priority while they fit."""
    size = lambda it: est(len(it["text"]) + len(it["label"]) + len(it["ref"]) + 12)
    used = sum(size(i) for i in items if i["pri"] == CRITICAL)
    over, chosen, cut = used > budget, {id(i) for i in items if i["pri"] == CRITICAL}, []
    for it in sorted((i for i in items if i["pri"] != CRITICAL), key=lambda i: i["pri"]):
        if used + size(it) <= budget:
            used += size(it)
            chosen.add(id(it))
        else:
            cut.append(it)
    return [i for i in items if id(i) in chosen], cut, used, over


def build(P, task, target=None, budget=None, match=None, para=None, last=None) -> dict:
    """Build or reuse a pack. Reuse requires every consulted file, and the file list, unchanged."""
    if task not in BUDGETS:
        raise Refused(f"Unknown pack '{task}'. Use: {', '.join(BUDGETS)}")
    if task not in ("story", "audit") and not target:
        raise Refused(f"pack {task} needs a target")
    budget = budget or BUDGETS[task]
    if task not in ("story", "character") and target:
        target = outline.scene(P, target)["id"]
    ident = sha(repr((PACK_VERSION, task, target, budget, match, para, last)))
    store = P.root / ".engine" / "packs"
    slot = store / f"{ident}.json"
    listing = sha(repr(P.db.execute(
        "SELECT path FROM files WHERE kind NOT IN ('proposal','summary') ORDER BY path").fetchall())
        + repr(P.db.execute("SELECT * FROM entities ORDER BY path").fetchall())
        + repr(P.ledger["entries"]) + repr([p["id"] for p in proposals(P)]))
    if slot.is_file():
        old = json.loads(slot.read_text("utf-8"))
        if old["listing"] == listing and all(
                (sha(t) if (t := P.text(f)) is not None else "missing") == h
                for f, h in old["deps"].items()):
            P.metric["hit"] = 1
            old["pack"]["cache"] = "hit"
            return old["pack"]
    P.metric["miss"] = 1
    P.reads.clear()
    P.invalidate()  # so that every file consulted below is registered as a dependency
    b = Builder(P, task)
    if task == "story":
        _story_pack(b)
    elif task == "character":
        _character_pack(b, target)
    elif task == "audit":
        _audit_pack(b, target, last)
    else:
        s = outline.scene(P, target)
        if s["status"].lower() == "cut":
            raise Refused(f"{s['id']} is cut")
        if task.startswith("log"):
            _log_pack(b, s, task == "log-revise")
        elif task.startswith("prose"):
            _prose_pack(b, s, task == "prose-revise")
        else:
            _surgical_pack(b, s, match, para)
        b.scene_flags(s)
    items = sorted(b.items, key=lambda i: i["pri"])
    saved = _dedupe(items)
    emptied = [i for i in items if not i["text"]]
    kept, cut, used, over = _fit([i for i in items if i["text"]], budget)
    unapproved = {i["ref"].split("#")[0] for i in kept if i["status"] in ("draft", "changed")}
    if unapproved:
        b.warn.append(f"{len(unapproved)} sources lack current author approval (marked draft/changed)")
    if over:
        b.warn.insert(0, f"OVER BUDGET: critical context alone needs ~{used} est. tokens "
                         f"(budget {budget}); it is all included")
    for i in kept:
        i["sha"] = sha(i["label"] + i["status"] + i["text"])
    pack = dict(task=task, target=target, budget=budget, est_tokens=used, over=over, cache="miss",
                targets=b.target, warnings=b.warn, missing=list(dict.fromkeys(b.missing)),
                omitted=[f"{i['ref']} ~{est(i['text'])}t ({i['label']})" for i in cut],
                merged=[i["ref"] for i in emptied], dedup_chars=saved, items=kept)
    pack["id"] = sha(repr((ident, [i["sha"] for i in kept], b.warn, pack["missing"], pack["omitted"])))[:8]
    store.mkdir(parents=True, exist_ok=True)
    slot.write_text(json.dumps(dict(listing=listing, deps=P.reads, pack=pack), ensure_ascii=False), "utf-8")
    (store / f"{pack['id']}.items").write_text(json.dumps([i["sha"] for i in kept]), "utf-8")
    _prune(store)
    return pack


def _prune(store, keep=80):
    old = sorted(store.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True)[keep:]
    for p in old:
        p.unlink(missing_ok=True)


def render(P, pack, since=None, stat=False) -> str:
    """Pack as text. With `since`, sections unchanged from that earlier pack are not repeated."""
    name = f"{pack['task']} {pack['target'] or ''}".strip()
    head = [f"# PACK {name} | id {pack['id']} | ~{pack['est_tokens']} est. tokens of {pack['budget']} "
            f"| cache {pack['cache']}"]
    items, note = pack["items"], ""
    if since:
        if since == pack["id"]:
            return f"PACK {name} {since}: unchanged; the copy already in context is current"
        prior = P.root / ".engine" / "packs" / f"{since}.items"
        if prior.is_file():
            had = set(json.loads(prior.read_text("utf-8")))
            now = {i["sha"] for i in items}
            items = [i for i in items if i["sha"] not in had]
            note = (f"CHANGED SINCE {since}: {len(items)} sections below; {len(now & had)} unchanged and not "
                    f"repeated; {len(had - now)} superseded or removed")
        else:
            note = f"(pack {since} is no longer on record; full pack follows)"
    head += [f"TARGET (read separately to edit): {t}" for t in pack["targets"]]
    head += [f"WARNING: {w}" for w in pack["warnings"]]
    head += [f"MISSING: {m}" for m in pack["missing"]]
    head += [f"OMITTED (budget): {o}" for o in pack["omitted"]]
    if note:
        head.append(note)
    if stat:
        head += [f"- {i['label']} | {i['ref']} | {i['status'] or '-'} | ~{est(i['text'])}t" for i in items]
        return "\n".join(head)
    body = "\n\n".join(
        f"## {i['label']}\n<{i['ref']}{' | ' + i['status'] if i['status'] else ''}>\n{i['text']}"
        for i in items)
    out = "\n".join(head) + ("\n\n" + body if body else "")
    P.metric["sections"] += len(items)
    P.metric["files"] += len({i["ref"].split("#")[0] for i in items})
    P.metric["dedup_chars"] = pack["dedup_chars"]
    rel = f"Memory/Context Packs/{name}.md"
    P.path(rel).parent.mkdir(parents=True, exist_ok=True)
    P.path(rel).write_text(out + "\n", "utf-8", newline="\n")
    if len(out) > INLINE_LIMIT:
        P.metric["chars"] += len(out)
        return "\n".join(head) + f"\nPACK TOO LONG TO PRINT: read {rel}"
    return out


def chain(P, first, last=None) -> str:
    """Realization -> next Double Down pairs for judging causality. The judgement is Claude's."""
    ss = outline.scenes(P)
    a = outline.scene(P, first)["pos"]
    z = outline.scene(P, last)["pos"] if last else 10 ** 6
    out = []
    for s in (s for s in ss if a <= s["pos"] <= z):
        pp = outline.neighbours(P, s["id"])["prev_pov"]
        if not pp or (last and pp["pos"] < a):
            continue
        def beat(x, name):
            t = P.text(outline.scene_path(P, x["id"], "log"))
            return (parse_log(t)["beats"].get(name) if t else None) or "(not established)"
        out.append(f"{pp['id']} Belief: {beat(pp, 'Belief')}\n{pp['id']} Realization: "
                   f"{beat(pp, 'Realization')}\n-> {s['id']} Double Down: {beat(s, 'Double Down')}")
    return "\n\n".join(out) or "No causal pairs in that range"


def footprint(P) -> list[tuple[str, int]]:
    """Largest sections in documents that packs load, for optimisation work."""
    rows = P.db.execute("SELECT s.path, s.heading, s.chars FROM sections s JOIN files f USING(path) "
                        "WHERE f.kind NOT IN ('prose','log','proposal','outline') AND s.start>0 "
                        "ORDER BY s.chars DESC LIMIT 8").fetchall()
    return [(f"{p}#{h}", est(n)) for p, h, n in rows]

