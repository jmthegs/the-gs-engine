---
name: initialise-novel
description: Establish or revise a novel's foundations with the author - premise, the story's point, story-level Third Rail, themes, narrative rules and prose conventions. Use when starting a novel or when the author wants to develop the premise. Not for plotting, individual characters or scenes.
---

# Initialise novel

**Inputs** the author's ideas, however partial. **Outputs** `Story Foundations/*`, `Style/Prose Conventions.md`. **Depends on** nothing upstream.

**Context** `python Engine pack story`. If the structure is missing, run `init --title "…"` first. For a separate new book: `init --dest <folder> --title "…"`.

## Procedure

Develop in this order, one topic per exchange. Each answer narrows the next.

1. **Premise.** What draws the author to this story? Find the situation that forces someone to change.
2. **Protagonist under pressure.** Who has the most to lose from this exact situation? What did they want long before page one?
3. **Story-level Third Rail.** Read `../develop-character/references/third-rail.md`. Test whether the external problem could be solved *without* confronting the misbelief. If it could, the plot and the person are not yet one story; say so.
4. **The point.** What does the struggle suggest about being human? Derive it from the Third Rail rather than choosing a moral.
5. **Themes and narrative rules.** POV policy, chronology, what magic may never solve.
6. **Prose conventions.** Confirm tense, spelling, dialogue marks. Free indirect discourse is fixed.

In each exchange ask at most three pointed questions, or offer two or three distinct options with the consequence of each. Build on the author's own words.

## Limits

- Write only what the author has decided. Leave undecided sections empty; never fill a template for completeness.
- Do not name characters, places or events the author has not given you.
- Keep Third Rail and Narrative Rules under about 250 words each: every Logic Log loads them.

## Validate

Read back each finished document as a two-line summary and ask for approval, then `approve "<path>" --note "…"`. When premise and Third Rail are approved, suggest develop-character for the protagonist.
