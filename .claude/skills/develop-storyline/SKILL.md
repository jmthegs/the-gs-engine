---
name: develop-storyline
description: Develop the master storyline - causal plot structure, parts, character arcs, Third Rail progression across the book, and plot threads. Use for what happens and why at book or part level. Not for listing individual scenes (plan-scenes) or for one scene's beats (draft-scene-logic-log).
---

# Develop storyline

**Inputs** approved foundations, protagonist, author direction. **Outputs** `Storyline/Master Storyline.md`, `Storyline/Character Arcs/<id>.md`, `Storyline/Plot Threads/<id>.md`. **Depends on** Story Foundations, Characters.

**Context** `python Engine pack story`, then `get <id>#Misbelief` and similar only for characters whose arc is in question.

## Procedure

1. **Before the story:** what already happened that makes page one inevitable, and what the protagonist wants as it opens.
2. **Causal spine:** write each turn as *external event → what it means to the protagonist, given the misbelief → the choice that meaning produces → the next event that choice causes*. Join turns with "because" or "therefore". Where only "and then" fits, the link is missing: raise it.
3. **Third Rail progression:** place reinforcement, doubt, resistance, experimentation, regression, recognition and transformation along the spine. The cost of holding the misbelief must rise; confidence in it need not fall steadily. See `../develop-character/references/third-rail.md` if its terms are in doubt.
4. **Arcs:** for each character who changes (or pointedly refuses to), list ordered turns and the cause of each. Antagonists act from their own logic.
5. **Threads:** open one only for a question the reader will carry between scenes. Create it from `template thread`.
6. **Parts:** each ends when a strategy for protecting the misbelief is exhausted, not at a convenient page count.

## Limits

- Work at the level asked for. Do not outline scenes or write beats.
- Offer options at genuine forks, with what each forecloses. The author chooses.
- Targeted edits to approved documents, and only once the change is agreed.

## Validate

Remove each turn: if later turns still happen, it is not load-bearing. Check that the protagonist's own choices, not coincidence, cause the worst outcomes. Then request approval: `approve "Storyline/Master Storyline.md" --note "…"`, `approve arc:<id> --note "…"`. After revising an approved storyline, report `stale` output in one line.
