# Novel Engine

A local, reusable engine for developing and writing a long-form fantasy novel with Claude Code, built on Lisa Cron's method: the Third Rail, misbelief, subjective logic and Scene Logic Logs. Prose is written in third-person free indirect discourse.

You talk to Claude. Claude runs the engine. You never need the commands below.

**Requires** Claude Code and Python 3.10+ (developed and tested on 3.14, Windows). No packages, services or API keys.

## What to say

- "Help me develop the premise of my fantasy novel."
- "Develop this character's misbelief and Third Rail."
- "Outline the first part of the novel."
- "Create the Logic Log for Scene 12."
- "Strengthen the Ouch without changing the established misbelief."
- "Does Scene 12's Realization cause Scene 13's Double Down?"
- "Write Scene 12." (Standard Mode) / "Revise this confrontation in Deep Mode." / "Rewrite only the final paragraph in Surgical Mode."
- "What does this character know at this point?" / "Audit the timeline." / "Show unresolved plot threads."
- "Compile the current manuscript."
- "Is our context retrieval becoming inefficient?"

"Scene 12" always means the ID `S12`. IDs never change, so a scene added later between S12 and S13 might be S31.

## How it works

```text
Foundations & canon → Storyline & arcs → Master Scene Outline → Logic Logs → Preparation & state → Prose
```

- **Authority flows one way.** Prose cannot change a Logic Log, and nothing changes canon without your approval. Details invented while drafting become proposals.
- **Approval is tied to content.** `Memory/ledger.json` stores what you approved and the version of everything it rested on. Edit an approved log and its approval lapses. Change something upstream and the work below is listed as *potentially stale*; it is never rewritten automatically.
- **Context packs.** Claude receives only what a task needs, with sources, gaps and conflicts stated. Critical material is never dropped to fit a budget; anything left out is named.
- **Memory** records each scene's changes per character, so state can be read at any point in story time, including around flashbacks.
- **Recovery.** Every version of a document the engine sees is copied to `.snapshots/`. Ask "restore the previous version of Scene 12". Git remains the stronger backup.

| Folder | Contents |
|---|---|
| `Story Foundations`, `Storyline`, `Characters`, `Worldbuilding`, `Style` | Canon, in Markdown |
| `Logic Logs`, `Manuscripts` | Paired files, `Part N/S12 - Title.md` |
| `Memory` | Scene preparation, character states, summaries, events, approval ledger |
| `Proposals`, `Exports` | Undecided additions; compiled output |
| `Engine`, `.claude/skills` | The engine and the twelve skills |
| `.engine`, `Memory/Context Packs` | Derived: delete freely, rebuilt automatically |

## Skills

`initialise-novel` · `develop-storyline` · `develop-character` · `develop-worldbuilding` · `plan-scenes` · `draft-scene-logic-log` · `write-scene-prose` · `revise-scene-prose` · `audit-continuity` · `update-narrative-state` · `compile-manuscript` · `optimise-context`

## Commands

`python Engine <command>`; `-h` on any command shows its options, `--json` gives structured output.

| Purpose | Commands |
|---|---|
| Project | `init` `status` `index` `template` |
| Scenes | `scene list/show/new/move` `chain` `passage` |
| Retrieval | `pack` `get` `find` |
| Memory | `state` `knows` `threads` `timeline` |
| Authority | `approve` `record` `stale` `propose` `proposal` `history` |
| Checking | `check all/log/prose/files/deps/timeline/state` |
| Output and cost | `compile` `stats` `usage` `bench` |

Another novel: `python Engine init --dest "D:/Books/Second" --title "…"` copies the engine and skills into a new blank project.

Tests: `python -m unittest discover -s Engine/tests -t Engine`. They use synthetic data in temporary folders.

## Optional: write guard

The engine refuses to build a drafting pack for, or record prose against, an unapproved Logic Log, and `check` reports any violation. A hook can also block the write itself, protect the ledger, and ask you before an approved document is replaced wholesale. It is **not installed**. To enable it, put this in `.claude/settings.json`; the `permissions` block is separate and only stops Claude Code asking before each engine command.

```json
{
  "permissions": { "allow": ["Bash(python Engine *)", "PowerShell(python Engine *)"] },
  "hooks": { "PreToolUse": [ { "matcher": "Write|Edit", "hooks": [
    { "type": "command", "command": "python \"$CLAUDE_PROJECT_DIR/Engine\" guard", "timeout": 20 }
  ] } ] }
}
```

## Measuring cost

- Figures marked *estimated* are characters ÷ 3.6, not real token counts.
- `bench S12` compares the context loaded by six approaches. `bench --synthetic 60` does so without a novel. Neither counts generated text or thinking, which usually dominate drafting.
- `usage` reads actual token counts from Claude Code's local transcripts. `bench --start deep`, do the work, `bench --stop deep` records the real difference. That transcript format is undocumented and may change. Claude Code's own `/usage` and `/context` are authoritative.

## Limitations

- Code checks structure: presence, order, references, dates, declared states. Whether an Ouch truly hurts is Claude's judgement, and finally yours.
- First-person and filter-word checks are lexical. They produce false positives and cannot recognise free indirect discourse.
- Knowledge tracking is only as good as what is recorded after each approved scene.
- Approval is recorded by Claude on your word. The engine cannot verify who said yes; the ledger keeps the quoted words for you to check.
- Terms in the glossary and names of places are matched literally, so unnamed allusions are not retrieved. List vital sources in the scene's `Canon` field.
- Project files stay local, but anything Claude reads is processed under Anthropic's terms.
