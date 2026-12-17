---
name: plan-scenes
description: Develop the Master Scene Outline - which scenes exist, in what order, whose point of view, where and when, and what each depends on. Use to outline a part, or to add, move, rename, merge or cut scenes. Not for the eleven beats of a scene (draft-scene-logic-log).
---

# Plan scenes

**Inputs** approved storyline and arcs. **Outputs** `Logic Logs/Master Scene Outline.md`. **Depends on** Master Storyline, Character Arcs, threads.

**Context** `python Engine pack story`. For local changes, `scene list` and `scene show S12` are enough.

## Procedure

1. Take one part at a time. Turn each storyline turn into the fewest scenes that let the reader live it.
2. For each scene settle: the plan a character brings into it, how the world denies that plan, and what this does to the Third Rail. If nobody's belief is tested it is not a scene: summarise it or fold it into a neighbour.
3. Choose as POV the character with the most at stake in their misbelief at that moment.
4. Create with `scene new "Title" --part 1 --pov id --location id --day N --time dusk --cast "a, b" --threads "t" --canon "id#Section" --purpose "…"`. For a whole part, editing the outline directly in its documented format is cheaper.
   - `Canon` lists only what the scene cannot be written without: it is loaded as critical context.
   - `Day` is a story-day number; mark a departure from chronology with `Flashback: yes`.
   - `Follows` only when the causal predecessor is not this POV's previous scene.
5. Reorder, rename or re-part with `scene move`. Cut with `- Status: cut`. IDs never change.

Purpose is one or two sentences: the external change, and what is tested. The psychology belongs in the Logic Log.

## Limits

Do not write beats or prose, or invent plot the storyline does not support; propose the storyline change instead.

## Validate

`check files`, `check deps`, `check timeline`. Then judge: read the purposes in order, joined by "therefore". Ask for approval and run `approve "Logic Logs/Master Scene Outline.md" --note "…"`. If existing logs are affected, report `stale`.
