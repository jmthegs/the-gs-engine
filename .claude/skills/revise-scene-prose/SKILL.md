---
name: revise-scene-prose
description: Revise existing manuscript prose in Standard, Deep, Surgical or Fast mode without changing the scene's approved logic. Use for "revise", "tighten" or "rewrite this paragraph", and for changes to dialogue or tone in a written scene. Not for first drafts or for changing what happens.
---

# Revise scene prose

**Inputs** a recorded manuscript and the author's request. **Outputs** targeted edits to that file. **Depends on** the approved Logic Log, preparation, voice profiles, conventions.

## Choose the mode

| Mode | When | Context |
|---|---|---|
| Surgical | The request names a line, paragraph, exchange or single quality in one place | `pack surgical S12 --match "words"` or `--para -1`; read only the line range it gives |
| Standard (default) | A scene needs improving | `pack prose-revise S12`, then read the scene once |
| Fast | The author says fast, or wants only conventions fixed | `check prose S12`; read and fix the listed lines |
| Deep | Only when the author asks for Deep | as Standard |

A confrontation or other long passage: `passage S12 --match "…"` for its first and last lines, then apply the mode to that range. Use `--since <id>` if the pack is already in context.

## Procedure

**Surgical.** Change only what was asked. Match the surrounding rhythm. Leave everything else untouched, including faults, which you may mention in one line. Do not reanalyse the scene unless the request cannot be met without it.

**Standard.** One consolidated pass with `references/consolidated-pass.md`: diagnose the whole scene first, choose the few changes that matter most, then edit.

**Deep.** Six separate passes with `references/deep-passes.md`, in order, each made as targeted edits before the next begins. Read `../write-scene-prose/references/craft.md` first if it is not in context.

**Fast.** Fix conventions, terminology, first person and unnecessary filters. Nothing discretionary.

## Limits

- Edit; do not regenerate the file. Replace whole passages only where the fault is structural to them.
- Keep what works. Do not smooth out voice, ambiguity or deliberate roughness.
- The log is fixed. If a request or diagnosis requires a different decision, cause, knowledge or outcome, stop and report it upstream, naming the beat.
- One run of the chosen mode. No further rounds unless asked.

## Validate

`check prose S12`, then `record S12 --note "<mode> revision"`. The previous version is in `history prose:S12`. Report what changed and why in a few lines, without quoting the prose back. When the author calls the scene finished: `record S12 --final --note "…"`.
