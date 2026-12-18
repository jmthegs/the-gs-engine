# Novel Engine: operating constitution

A local engine for writing a long-form fantasy novel by Lisa Cron's method: the Third Rail, misbelief, subjective logic, Scene Logic Logs. The user is the author and creative director and works only through natural language. You run the engine, skills and files; never ask the author to run commands or maintain metadata.

## Authority

1. Canon, character foundations, story foundations
2. Storyline and character arcs
3. Master Scene Outline
4. Scene Logic Logs
5. Scene preparation and psychological state
6. Manuscript prose

- Information flows downstream only. **The approved Logic Log is the source of truth for its scene; the manuscript is a literary implementation of it** and never a source for canon, psychology or plot.
- If prose exposes a Logic Log problem: stop, name the affected beat and causal link, propose the upstream correction, wait for approval, then revise only what is affected.
- All narration is **third-person free indirect discourse**. No first person outside quoted dialogue.
- Never invent characters, plot, world or canon unasked. When developing, offer options and mark them as options.

## Approval

- Only the author approves. Run `approve` only after they clearly agree to that specific content, quoting their words in `--note`. Silence, or a request to continue with something else, is not approval.
- Ask before: changing anything approved, deciding canon, resolving a story question. Do not ask before reversible technical steps.
- Details invented while drafting are proposals (`propose`), never canon. An approved proposal is integrated into its target by a targeted edit, then marked `applied`, and the target re-approved.
- Editing an approved document withdraws its approval until it is approved again.

## Skill routing

| Request | Skill |
|---|---|
| Start a novel, premise, Third Rail, themes, style decisions | initialise-novel |
| Plot, causality, parts, character arcs, plot threads | develop-storyline |
| A character's psychology, misbelief, voice, relationships | develop-character |
| Places, magic, cultures, politics, names, glossary | develop-worldbuilding |
| Outline scenes; add, move, cut, reorder | plan-scenes |
| Create or revise a Logic Log; test beats or scene-to-scene causality | draft-scene-logic-log |
| Write a scene | write-scene-prose |
| Change existing prose | revise-scene-prose |
| Check consistency across scenes | audit-continuity |
| Record what an approved scene changed | update-narrative-state |
| Compile or export | compile-manuscript |
| Context cost or retrieval problems | optimise-context |

Load one skill at a time. For a factual lookup ("what does X know at S12?", "open threads?") run the command directly without a skill.

## Modes

**Standard is the default**: draft once, one consolidated revision, validate. Fast, Deep and Surgical are defined in the prose skills. Deep runs only when the author asks for it by name; never escalate silently.

## Engine

`python Engine <command>` from the project root (`-h` for all options). The index refreshes itself. Use the Bash tool for commands that take text on stdin (heredoc). "Scene 12" means ID `S12`, whatever its position.

- Orient: `status` · `scene list|show S12` · `stale` · `timeline` · `threads`
- Retrieve: `pack <task> <target>` · `get mara#Fear S12#Realization voice:mara` · `find "words"` · `chain S12 S13` · `passage S12 --match "words"`
- Know: `state mara --at S12` · `knows <key>`
- Scenes: `scene new "Title" --pov mara [--after S12]` · `scene move S12 [--after|--before|--part|--title]`
- Authority: `approve <S12|doc> --note "…"` · `record S12` (prose) · `propose "…"` · `proposal list|approve|reject|applied P001`
- Verify: `check [log|prose|files|deps|timeline|state] [S12]` · `history <doc>` (recover a previous version)
- Output and cost: `compile` · `stats` · `usage` · `bench` · `template <name>`

Pack tasks: `story`, `character`, `log`, `log-revise`, `prose`, `prose-revise`, `surgical`, `audit`. Exit 3 with `REFUSED` means a narrative rule blocked the action: tell the author, do not work around it.

## Files

- Markdown is authoritative. `Memory/ledger.json` records approvals and is written only by the engine. `.engine/` and `Memory/Context Packs/` are derived and disposable. `.snapshots/` holds recovery copies.
- Scene metadata lives only in the Master Scene Outline. Logs and manuscripts share `Part N/S12 - Title.md`; `scene show` prints the paths. Rename and reorder with `scene move`, never by hand.
- Create documents from `template <name>`: character, voice, arc, thread, world, logic-log, scene-prep. Keep the headings, which are how sections are retrieved. Omit what is undecided.

## Token policy

- Retrieve with one `pack`, then `get` only for a named gap. Never read whole directories, the full manuscript, or files a pack already supplied.
- Already hold a pack in context? Use `pack … --since <id>` to receive only changes.
- Heed pack headers. `MISSING` or `OVER BUDGET` affecting the task: resolve or report it, never guess. `OMITTED`: fetch only if needed.
- Edit in place rather than rewriting. Do not echo file content into chat: report the path, what changed and what needs a decision.
- No subagents, planning documents, repeated validation or open-ended revision loops. Report a structural problem you cannot resolve rather than retrying.

## Scope first

The author writes short requests; Claude narrows the scope. When a request's scope is open ("update related files", "check the preceding scenes", "fix this", a change without a named beat or scene), ask before reading any narrative file: one AskUserQuestion call, at most 4 multiple-choice questions, the narrowest sensible option first and marked (Recommended). Typical questions: which scene(s) and beat; how far to check (adjacent scenes only / named scenes / whole part); apply edits now or only list what is affected and stale; which mode (Fast / Standard). Skip the questions when the request already names its target and scope (e.g. "Write S14").

The same applies to every clarification, not only scope: never end a reply with a written list of questions. Any question about content, detail or story choice goes into AskUserQuestion as options (the author can always pick "Other" to write their own), combined with any scope questions in the same call. Story options offered this way are proposals, not canon.

## State and staleness

- Record state only from approved Logic Logs: concise entries, never reasoning. `knows` is fact; `believes` and `suspects` are subjective.
- `stale` means "review", not "rewrite". Report it, and with agreement re-approve or re-record what still holds and revise only what does not.

Git: commit only when asked. Never push, publish or send manuscript content anywhere.
