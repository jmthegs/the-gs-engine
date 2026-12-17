---
name: develop-character
description: Create or revise a character's foundations - deep desire, misbelief and its origin, fear, protective behaviour, agenda, relationships, and voice profile. Use for requests about who a character is, why they act, or how they sound. Not for their arc across the plot (develop-storyline) or their state in a scene (update-narrative-state).
---

# Develop character

**Inputs** a character or a need in the story. **Outputs** `Characters/<Name>.md`, `Style/Voice Profiles/<id>.md`. **Depends on** premise and Third Rail.

**Context** `python Engine pack character <id>`; it reports what does not exist yet. New files start from `template character` and `template voice`.

## Procedure

1. Read `references/third-rail.md` when working on desire, misbelief, fear or contradiction. Skip it for voice or minor edits.
2. **POV and major characters:** develop in causal order: formative moment, misbelief, what it protects, how it defeats the desire. Offer alternatives that would produce *different novels*, not variations in wording.
3. **Other characters:** give each an agenda that would exist without the protagonist, one fear, and one form of leverage. Give them a misbelief only if the story needs it.
4. **Relationships:** what each wants from the other, what is owed, what is never said. One line each.
5. **Voice:** derive it from life, not mannerism. Education, trade, class, region and what they were punished for saying determine vocabulary, first things noticed, sources of metaphor, and how they refuse or ask. Record what changes under pressure. Give two or three invented sample phrases only if the author wants them.

## Limits

- `Essentials` and `Agenda` are what other scenes load: keep them self-contained and under about 120 words together.
- State each fact once. Do not restate psychology in the voice profile.
- Changing an approved misbelief, origin or relationship is an upstream change. Describe what it would unsettle (`stale` shows this after the edit) and get agreement first.

## Validate

Remove the misbelief: would this person still make their costliest choices? If so, it is not yet the misbelief. Then ask for approval and run `approve <id> --note "…"` and, for the profile, `approve voice:<id> --note "…"`. Run `check files` after adding a character.
