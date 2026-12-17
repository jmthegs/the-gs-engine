---
name: develop-worldbuilding
description: Create or maintain fantasy worldbuilding - locations, cultures, magic, politics, religions, history, languages, naming and the glossary. Use for questions about how the world works or what things are called. Not for character psychology or plot.
---

# Develop worldbuilding

**Inputs** an author idea or a need exposed by a scene. **Outputs** `Worldbuilding/**`, the Glossary, `Languages and Naming.md`. **Depends on** premise and narrative rules.

**Context** `python Engine find "<concept>" --kind world` before creating anything, then `get` the few sections that bear on it. Check `Languages and Naming.md` before coining a name. Do not load the directory.

## Procedure

1. Ask what the story needs this element to *do*: what choice it forces, what it denies, whom it favours.
2. Develop outward from consequence: who pays for it, who profits, what people do daily because of it, what they no longer notice, what they argue about, what it makes impossible to say.
3. For magic and institutions fix cost, limit and failure first. Power without cost cannot press on the Third Rail.
4. Record from `template world`, one document per concept, in the matching folder. `Essentials` is what scenes load: self-contained, three to six sentences. Put hard constraints in `Rules and Costs` and everything else in `Detail`.
5. New term: one glossary line, `- **Term** — definition (avoid: variant)`. Variants listed under `avoid` are then caught automatically in prose.
6. Off-page dated events go in `Memory/Timeline/Events.md`.

## Limits

- Build what is needed now and note open questions; do not fill out an encyclopaedia.
- Offer candidates for names and rules. Nothing is canon until approved.
- If a new rule conflicts with an approved one, quote both sources and ask. Never reconcile silently.

## Validate

`check files` for reference and ID integrity. Judge for yourself: would approved scenes still work under this rule? Then `approve <id> --note "…"`.
