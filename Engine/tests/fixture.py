"""Synthetic project built in a temporary folder. Deliberately dull: it must never resemble a novel."""
from __future__ import annotations

import random

from core import CONVENTIONS, OUTLINE, PREMISE, RULES, STORYLINE, THEMES, THIRD_RAIL, Project
from indexing import outline, refresh

WORDS = ("counter ledger column marker figure number panel switch socket handle drawer label folder "
         "carton stapler binder corridor window blind lamp desk chair kettle printer cable monitor").split()


def filler(rng, n):
    out = []
    while n > 0:
        k = min(n, rng.randint(7, 16))
        out.append(("The " + " ".join(rng.choice(WORDS) for _ in range(k))).strip() + ".")
        n -= k
    return " ".join(out)


def log_text(sid, title, n=1, **over):
    beats = {
        "Background": f"Alpha once miscounted batch {n} and was blamed for it.",
        "Double Down": f"I will count batch {n} twice, alone.",
        "Scene Launch": f"I take batch {n} to the desk and begin.",
        "Belief": f"If I finish batch {n} alone, then Beta will sign it, because help is a trap.",
        "Internal Goal": f"I want batch {n} to prove I can be trusted.",
        "Inciting Incident": f"Beta reads my batch {n} and does not sign.",
        "Ouch": f"I hear that batch {n} was never the problem; I am.",
        "Escalation": f"I recount batch {n}, so Beta calls a supervisor, and therefore I hide the sheet.",
        "Mirror": f"I see my own hand covering the batch {n} figures.",
        "Breaking Point": f"I hand over the batch {n} sheet and lose the desk.",
        "Realization": f"I think help with batch {n} cost me less than hiding did.",
    }
    beats.update(over)
    body = "\n\n".join(f"**{k}:** {v}" for k, v in beats.items() if v is not None)
    return (f"# Scene structure\n\n## {sid} — {title}\n\n{body}\n\n## Movement\n\nAlpha counts, Beta refuses, "
            f"Alpha gives way over batch {n}.\n\n# Emotional state\n\nTense.\n\n# Subjective thoughts\n\nIt is "
            f"only counting.\n\n# Environment\n\nOffice One, desk {n}.\n\n# Gaps to develop\n\nNone.\n")


def character(cid, name, rng, words=60):
    heads = ["Essentials", "Agenda", "Deep Desire", "Misbelief", "Origin of the Misbelief", "Fear",
             "Protective Behaviour", "Contradiction", "Formative History", "Relationships"]
    body = "\n\n".join(f"## {h}\n\n{name} {h.lower()}: {filler(rng, words)}" for h in heads)
    return f"---\nid: {cid}\nname: {name}\naliases: []\n---\n# {name}\n\n{body}\n"


def build_fixture(root, scenes=3, approve=True) -> Project:
    """A project with `scenes` scenes, alternating nothing: one POV, approved logs, recorded prose."""
    rng = random.Random(7)
    P = Project(root)
    big = scenes > 5
    w = P.write
    w(PREMISE, f"---\ntitle: Fixture\n---\n# Story Premise\n\n## Premise\n\n{filler(rng, 60)}")
    w(THIRD_RAIL, f"# Third Rail\n\n## Protagonist's Deep Desire\n\n{filler(rng, 60)}")
    w(THEMES, f"# Themes\n\n## Central Question\n\n{filler(rng, 30)}")
    w(RULES, f"# Narrative Rules\n\n## Point of View\n\n{filler(rng, 30)}")
    w(STORYLINE, f"# Master Storyline\n\n## Causal Spine\n\n{filler(rng, 600 if big else 60)}")
    w(CONVENTIONS, "# Prose Conventions\n\n- Third person only.\n- Past tense.")
    w("Worldbuilding/Glossary.md", "# Glossary\n\n- **Tallysheet** — the counting form (avoid: scoresheet)\n"
                                   "- **Vellgate** — a door nobody uses")
    for cid, name in [("alpha", "Alpha Test"), ("beta", "Beta Test")] + (
            [(f"extra-{i}", f"Extra{i} Test") for i in range(10)] if big else []):
        w(f"Characters/{name}.md", character(cid, name, rng))
    w("Style/Voice Profiles/alpha.md", "---\ncharacter: alpha\nname: Alpha Test\n---\n# Voice\n\n"
      "## Narrative voice\n\nCounts things. Short clauses.\n\n## Dialogue voice\n\nAnswers with numbers.")
    w("Storyline/Character Arcs/alpha.md", "---\ncharacter: alpha\nname: Alpha Test\n---\n# Arc\n\n"
      f"## Essentials\n\n{filler(rng, 40)}")
    w("Storyline/Plot Threads/count.md", "---\nid: count\nname: The count\n---\n# The count\n\n"
      "## Question\n\nWho miscounted?\n\n## Movements\n")
    w("Worldbuilding/Locations/Office One.md", "---\nid: office-one\nname: Office One\n---\n# Office One\n\n"
      f"## Essentials\n\nA room with desks. {filler(rng, 40)}")
    for i in range(12 if big else 2):
        w(f"Worldbuilding/Magic/Rule {i}.md", f"---\nid: rule-{i}\nname: Rule{i}\n---\n# Rule {i}\n\n"
          f"## Essentials\n\n{filler(rng, 60)}\n\n## Detail\n\n{filler(rng, 300)}")
    entries = [f"### S{i:02d} — Batch {i}\n\n- POV: alpha\n- Location: office-one\n- Day: {i}\n- Time: morning\n"
               f"- Cast: beta\n- Threads: count\n- Canon: rule-0#Essentials\n\nBatch {i} is counted."
               for i in range(1, scenes + 1)]
    w(OUTLINE, "# Master Scene Outline\n\n## Part 1\n\n" + "\n\n".join(entries))
    refresh(P)
    for i in range(1, scenes + 1):
        sid = f"S{i:02d}"
        w(outline.scene_path(P, sid, "log"), log_text(sid, f"Batch {i}", i))
        w(f"Memory/Scene States/{sid}.md", f"# Scene preparation — {sid}\n\n## Belief spine\n\n"
          f"1. Belief: batch {i} alone.\n\n## Staging\n\nOne Tallysheet on desk {i}.")
    refresh(P)
    if approve:
        import dependencies as deps
        from memory import states
        for i in range(1, scenes + 1):
            sid = f"S{i:02d}"
            deps.approve(P, sid, "fixture")
            length = 1500 if big else 90
            paras = "\n\n".join(filler(rng, 90) for _ in range(max(length // 90, 1)))
            w(outline.scene_path(P, sid, "prose"), f"# {sid} — Batch {i}\n\nAlpha counted batch {i}.\n\n{paras}"
              f"\n\nThe last line of batch {i} was dry.")
            refresh(P)
            deps.record_prose(P, sid, "fixture", False)
            states.record(P, sid, "alpha", f"- location: desk {i}\n- knows[batch-{i}]: batch {i} is short")
            refresh(P)
    return P
