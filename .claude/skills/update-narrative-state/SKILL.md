---
name: update-narrative-state
description: Record the persistent consequences of an approved scene - character states, knowledge, relationships, possessions, promises, plot-thread movements and a scene summary - and process proposals. Use after a Logic Log is approved, or when the author decides a pending proposal.
---

# Update narrative state

**Inputs** a scene with an approved log. **Outputs** `Memory/Character States/<id>.md`, thread movements, `Memory/Scene Summaries/S##.md`. **Depends on** the approved log and preparation.

**Context** normally already in the conversation. Otherwise `python Engine get prep:S12 S12` and, for a character with history, `state <id> --at S12` to reuse existing keys.

## Procedure

1. Record only what **changed**, per affected character, including non-POV characters. Each call replaces that character's block for that scene:

   ```bash
   python Engine state mara --set S12 <<'EOF'
   - location: the east granary
   - realization: asking for help is a debt, but a payable one
   - knows[forged-ledger]: the ledger was forged
   - believes[teren-betrayal]: Teren sold her name
   - relationship[teren]: owes him, resents it
   - possesses[brass-key]: -
   EOF
   ```

   - One value: `status location arc desire misbelief fear protection emotion physical realization`
   - Keyed: `knows believes suspects ignorant relationship possesses promise debt conflict`
   - `-` ends an entry. Reuse a key for the same matter everywhere: the same `[forged-ledger]` for all who know, suspect or are ignorant of it.
   - State before page one: `--set start`.
2. `knows` means true *and* known. What a character has wrong or cannot verify is `believes` or `suspects`. Never record an interpretation as fact.
3. Threads that moved: `threads --move <id> S12 opens|advances|complicates|resolves --text "…"`.
4. Write `Memory/Scene Summaries/S12.md`: a heading line, then two to four sentences on what happened and what it cost. No analysis.
5. `check state`.

## Proposals

Anything in the prose but not in the approved log is a proposal, not state. When the author decides: `proposal approve|reject P001 --note "…"`. If approved, make the targeted edit to its target document, run `proposal applied P001`, then re-approve the target with the same note.

## Limits

One short phrase per entry; no reasoning. Do not read the manuscript to find state. If the log leaves a consequence unclear, ask rather than infer.
