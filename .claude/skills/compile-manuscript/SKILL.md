---
name: compile-manuscript
description: Compile manuscript scenes in outline order into one readable file under Exports. Use for "compile", "export" or "give me the whole draft". Purely mechanical - does not read, edit or assess the prose.
---

# Compile manuscript

**Inputs** manuscript files and the outline. **Outputs** `Exports/<title>.md`. **Depends on** outline order.

1. Run `python Engine compile`. Options: `--part 1` for one part, `--titles` to show scene titles. Chapter headings come from `Chapter:` fields in the outline.
2. Report path, scenes, words, then `missing` and `potentially_stale` scenes if any.

**Limits** Do not open the compiled file or any manuscript. Do not fix problems found here; name them and stop. `Exports/` is derived: edits belong in `Manuscripts/`.

**Validate** The command's counts are the validation. Exit 3 means there was nothing to compile.
