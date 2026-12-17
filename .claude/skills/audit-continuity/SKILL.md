---
name: audit-continuity
description: Audit consistency across scenes - timeline, who knows what, relationships, canon, the psychological chain between scenes, and unresolved plot threads. Use for "audit", "check continuity" or "does this contradict". Reports findings only and never rewrites narrative content.
---

# Audit continuity

**Inputs** a scope: scene range, character, thread, or the whole book. **Outputs** a report in chat. **Depends on** logs, recorded states, outline.

## Procedure

1. **Deterministic first.** `python Engine check` covers structure, references, dependencies, timeline and state; add `stale`. These are facts: report them as such and do not re-derive them.
2. **Narrow.** A single question needs only one lookup: `timeline`, `knows <key>`, `state <id> --at S12`, `threads`, `chain S10 S14`.
3. **Semantic.** `pack audit S10 --to S14`. For a whole book go part by part, about eight to ten scenes each, and carry forward only findings. Judge:
   - **Psychology:** does each Double Down follow from that POV's last Realization? Has anyone un-learned something without a regression that explains it?
   - **Knowledge:** does anyone act on what they cannot know, or ignore what they do?
   - **Relationships:** is each shift in trust, debt or rank caused on the page?
   - **Canon:** does any cost, rule or custom lapse when inconvenient?
   - **Threads:** what has been opened and neglected, or resolved without being earned?
4. Open manuscript text only to confirm a specific suspicion: `passage S12 --match "…"` and read those lines.

## Report

Two lists, never mixed:

- **Deterministic:** finding and location.
- **Judgement:** finding, the evidence on both sides by reference (S12#Realization against S13#Double Down), confidence, and the furthest-upstream place a fix belongs.

Order by damage to the story. Say what was not examined. "No problem found" is a valid result; do not manufacture findings.

## Limits

Change nothing, approve nothing, propose no rewritten text. Offer the next step (which skill, which scene) and stop.
