---
name: write-scene-prose
description: Draft a scene's manuscript prose from its approved Logic Log, in third-person free indirect discourse. Use for "write scene 12", in Fast or Standard mode. Not for changing existing prose (revise-scene-prose) and never for redesigning story logic.
---

# Write scene prose

**Inputs** a scene with an approved Logic Log. **Outputs** `Manuscripts/Part N/S## - Title.md`. **Depends on** the Logic Log, its preparation, voice profiles, prose conventions.

**Context** `python Engine pack prose S12`. It refuses if the log is not approved: tell the author what is outstanding. Read `references/craft.md` once per session before drafting.

## Draft

1. Inherit the preparation. Do not repeat the analysis or restate the spine. Decide privately only what it leaves open: where to enter, what to dramatise or summarise, what the POV is paying attention to instead of what matters, which object or action carries the change, where to stop.
2. Write the whole scene once, as lived experience. The beats are causes beneath the surface: merge them, let one run under three pages of talk, let another pass in a clause. Never give each beat its own section, and never use the log's own phrasing for an insight.
3. First line: `# S12 — Title`. Nothing else in the file except prose.
4. Let length follow the material. Leave *Expected consequences* visibly true by the end.

## Modes

- **Standard (default):** draft; then one consolidated revision using `../revise-scene-prose/references/consolidated-pass.md`, made as targeted edits; then validate.
- **Fast:** draft; validate. No discretionary revision.
- **Deep:** only if the author names it. Draft, then follow Deep mode in revise-scene-prose.

## Validate

`python Engine check prose S12`. Fix errors. `first person` and terminology warnings are normally real; filter phrases are candidates, so keep those where perceiving is the event. One correction round. Then `record S12 --note "standard draft"`.

## Limits

- If the log cannot be dramatised as written, stop at that beat and follow the upstream procedure in CLAUDE.md. Do not quietly mend it in prose.
- Incidental texture is free. Anything a later scene could contradict (a name, rule, history, injury, promise) goes to `propose "…" --source S12`.
- Do not paste the prose into chat. Report path, word count, proposals made and anything the author should judge.
