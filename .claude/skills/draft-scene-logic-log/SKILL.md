---
name: draft-scene-logic-log
description: Create, revise or test a Scene Logic Log - the belief spine, the eleven beats, Movement and persistent scene preparation - including whether one scene's Realization causes the next Double Down. Use for "Logic Log", any named beat (Ouch, Mirror, Breaking Point and so on), or scene-level story logic. Never writes manuscript prose.
---

# Draft Scene Logic Log

**Inputs** a scene in the Master Scene Outline. **Outputs** the Logic Log and `Memory/Scene States/S##.md`. **Depends on** Third Rail, POV foundations and arc, the causal predecessor's Realization.

**Context** new log: `python Engine pack log S12`. Existing log: `pack log-revise S12`, then read the target files. Causality question only: `chain S12 S13` and nothing else.

Read `references/beats.md` when creating a log or repairing a beat.

## Create

1. Act on `MISSING` lines first. Without a POV misbelief there is nothing to test: stop and say so.
2. **Settle the seven-stage spine before any beat.** Z is the thread through all of it.
   1. Belief: if I do X, then Y, because Z.
   2. Need: getting Y would prove something important about me.
   3. Break: I do X; instead of Y, something else happens.
   4. Hurt: if Z is wrong, what does that mean about me?
   5. Defence: what do I try in order to preserve Z, and what does each attempt cost?
   6. Choice: what must I sacrifice to keep Z, and what to abandon it?
   7. Change: what do I now believe about Z?

   If the storyline leaves the spine genuinely open, give the author two or three spines in one line each and let them choose. Otherwise proceed.
3. Write the log from `template logic-log` at the path shown by `scene show S12`.
   - Exactly the eleven beats, in order, one or two concise sentences each.
   - Background in third person; the other ten in the POV character's first-person voice, in their words and not the method's.
   - Movement in third person: the fuller causal progression, practical detail, tactics and reactions, turn by turn. Do not restate the beats.
   - The remaining sections hold what is known. Real uncertainty goes in *Gaps to develop*.
4. Write the preparation from `template scene-prep`: concise settled answers, including the spine. Omit sections nothing has been decided about. Under *Expected consequences* list the state changes this scene would record. The prose skill relies on this file instead of repeating the analysis.

## Revise

Change only the beat named. Then check its neighbours in the argument (Belief ↔ Inciting Incident ↔ Ouch ↔ Breaking Point ↔ Realization) and adjust, or report, only what the change breaks. Constraints the author states, such as "keep the misbelief", are absolute. If the Realization changes, check the next scene with `chain`.

## Validate

1. `check log S12`: structure only.
2. Apply the tests in `references/beats.md` once. If a beat fails, repair the spine, never the transition. If it still fails after one repair, report it.
3. Present the belief, the break and the realization in three lines, plus any gaps. Ask for approval.
4. On approval: `approve S12 --note "…"`, then record consequences with update-narrative-state.

## Limits

No prose, and no new canon: new facts become proposals or gaps. One scene at a time unless asked for more.
