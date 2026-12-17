---
name: optimise-context
description: Diagnose and reduce context cost - oversized packs, bloated or duplicated sections, repeated retrievals, stale metadata - and run token benchmarks. Use when the author asks whether retrieval is efficient or a pack reports OVER BUDGET. Not for literary editing.
---

# Optimise context

**Inputs** local statistics. **Outputs** a short diagnosis and, with agreement, trimmed supporting documents. **Depends on** accumulated use; early on, say there is too little data.

## Procedure

1. `python Engine stats` and `stats --inefficiency`. For one pack: `pack <task> <target> --stat` lists sections and sizes without the text.
2. Match evidence to remedy:

   | Evidence | Remedy |
   |---|---|
   | Large `Essentials`, Third Rail, Narrative Rules, voice or conventions | Tighten; move detail to a lower section packs do not load |
   | The same retrieval repeated in a session | Use `--since <id>` |
   | Often omitted yet needed | Name the exact section in the scene's `Canon` field |
   | Loaded but never useful | Narrow `Cast` or `Canon` in the outline |
   | Over budget on critical items | Trim the sources; raise `--budget` only if all of it is needed |
   | Repeated `MISSING` | Create the document through its own skill |
   | `stale` backlog | Review and re-approve what still holds |

3. Benchmarks: `bench S12` compares estimated context per approach. For real figures, `bench --start <label>`, do the work, `bench --stop <label>`. `usage` reads actual token counts from local transcripts.

## Limits

- Never remove psychological foundations, canon constraints or craft requirements to save tokens. Quality outranks cost.
- Condensing an approved document is a change to it: show what would go, get approval, re-approve.
- Label estimates as estimates. Never state subscription percentages or savings that were not measured.

## Validate

Run the same `pack … --stat` before and after, and report both numbers.
