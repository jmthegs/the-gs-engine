"""Engine tests. Run: python -m unittest discover -s Engine/tests -t Engine"""
from __future__ import annotations

import contextlib
import io
import json
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import compilation
import context
import dependencies as deps
import indexing
import memory
import monitoring
import validation
from core import BEATS, CONVENTIONS, LEDGER, OUTLINE, THIRD_RAIL, Project, Refused, scene_id
from dependencies import guard
from indexing import outline
from memory import states
from tests.fixture import build_fixture, log_text

ENGINE = Path(__file__).resolve().parent.parent


class Base(unittest.TestCase):
    scenes, approve = 3, True

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.P = build_fixture(Path(self.tmp.name), self.scenes, self.approve)
        self.addCleanup(lambda: self.P.db and self.P.db.close())

    def log(self, sid):
        return outline.scene_path(self.P, sid, "log")

    def prose(self, sid):
        return outline.scene_path(self.P, sid, "prose")

    def edit(self, rel, old, new):
        text = self.P.text(rel)
        self.assertIn(old, text)
        self.P.write(rel, text.replace(old, new))
        indexing.refresh(self.P)

    def cli(self, *args, stdin=""):
        r = subprocess.run([sys.executable, str(ENGINE), "--root", self.tmp.name, *args],
                           input=stdin, capture_output=True, encoding="utf-8")
        self.assertNotIn("Traceback", r.stderr)
        return r.returncode, r.stdout


class Hierarchy(Base):
    def test_logs_and_manuscripts_are_separate_and_parallel(self):
        log, prose = self.log("S01"), self.prose("S01")
        self.assertTrue(log.startswith("Logic Logs/") and prose.startswith("Manuscripts/"))
        self.assertEqual(log.split("/", 1)[1], prose.split("/", 1)[1])

    def test_fixture_is_clean(self):
        bad = [f for f in validation.run(self.P) if f["level"] != "note"]
        self.assertEqual(bad, [])
        self.assertEqual(deps.stale(self.P), {"direct": {}, "indirect": {}})

    def test_manuscript_edit_never_alters_upstream(self):
        before = {k: v for k, v in self.P.ledger["entries"].items() if k.startswith("log:")}
        upstream = self.P.text(self.log("S01"))
        self.edit(self.prose("S01"), "Alpha counted batch 1.", "Alpha refused help forever.")
        self.assertEqual(self.P.text(self.log("S01")), upstream)
        self.assertEqual(deps.status(self.P, "log:S01"), "approved")
        self.assertEqual(deps.status(self.P, "prose:S01"), "edited")
        self.assertEqual(before, {k: v for k, v in self.P.ledger["entries"].items() if k.startswith("log:")})
        self.assertNotIn("refused help", context.render(self.P, context.build(self.P, "log-revise", "S01")))

    def test_editing_an_approved_log_withdraws_approval(self):
        self.edit(self.log("S02"), "lose the desk", "keep the desk")
        self.assertEqual(deps.status(self.P, "log:S02"), "changed")
        with self.assertRaises(Refused):
            context.build(self.P, "prose", "S02")
        with self.assertRaises(Refused):
            deps.record_prose(self.P, "S02", "x", False)

    def test_approval_requires_structure(self):
        self.P.write(self.log("S01"), log_text("S01", "Batch 1", Ouch=None))
        with self.assertRaisesRegex(Refused, "Ouch"):
            deps.approve(self.P, "S01", "x")


class Guard(Base):
    def verdict(self, tool, rel):
        v = guard.evaluate(self.P, tool, str(self.P.path(rel)))
        return v and v[0]

    def test_blocks_prose_without_approval(self):
        self.assertIsNone(self.verdict("Write", self.prose("S01")))
        del self.P.ledger["entries"]["log:S01"]
        self.P.save_ledger()
        self.assertEqual(self.verdict("Write", self.prose("S01")), "deny")
        self.assertEqual(self.verdict("Edit", self.prose("S01")), "deny")

    def test_changed_log_allows_edit_but_not_redraft(self):
        self.edit(self.log("S01"), "lose the desk", "keep the desk")
        self.assertIsNone(self.verdict("Edit", self.prose("S01")))
        self.assertEqual(self.verdict("Write", self.prose("S01")), "deny")

    def test_protects_ledger_approved_and_final_documents(self):
        self.assertEqual(self.verdict("Edit", LEDGER), "deny")
        self.assertEqual(self.verdict("Write", self.log("S01")), "ask")
        self.assertIsNone(self.verdict("Edit", self.log("S01")))
        deps.record_prose(self.P, "S01", "done", True)
        self.assertEqual(self.verdict("Write", self.prose("S01")), "ask")
        self.assertIsNone(self.verdict("Write", "README.md"))

    def test_snapshot_and_restore(self):
        rel = self.prose("S01")
        original = self.P.text(rel)
        self.verdict("Edit", rel)
        self.P.path(rel).write_text("overwritten", "utf-8")
        self.P.invalidate()
        guard.restore(self.P, rel, guard.history(self.P, rel)[0])
        self.assertEqual(self.P.text(rel), original)
        self.assertGreaterEqual(len(guard.history(self.P, rel)), 2)

    def test_versions_are_recoverable_without_the_hook(self):
        rel = self.prose("S01")
        original = self.P.text(rel)
        self.P.path(rel).write_text("overwritten by an ordinary editor", "utf-8")
        indexing.refresh(self.P)
        older = guard.history(self.P, rel)[1]
        guard.restore(self.P, rel, older)
        self.assertEqual(self.P.text(rel), original)

    def test_hook_protocol(self):
        payload = json.dumps({"tool_name": "Edit", "tool_input": {"file_path": str(self.P.path(LEDGER))}})
        code, out = self.cli("guard", stdin=payload)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["hookSpecificOutput"]["permissionDecision"], "deny")
        payload = json.dumps({"tool_name": "Write", "tool_input": {"file_path": "C:/elsewhere/x.md"}})
        self.assertEqual(self.cli("guard", stdin=payload), (0, ""))


class LogicLogs(Base):
    approve = False

    def problems(self, text, level="error"):
        self.P.write(self.log("S01"), text)
        return " ".join(f["msg"] for f in validation.check_log(self.P, "S01") if f["level"] == level)

    def test_every_beat_is_required(self):
        for b in BEATS:
            self.assertIn(b, self.problems(log_text("S01", "Batch 1", **{b: None})))
            self.assertIn(f"{b} is empty", self.problems(log_text("S01", "Batch 1", **{b: "..."})))

    def test_order_and_identity(self):
        t = log_text("S01", "Batch 1")
        swapped = t.replace("**Ouch:**", "**X:**").replace("**Mirror:**", "**Ouch:**").replace("**X:**", "**Mirror:**")
        self.assertIn("out of order", self.problems(swapped))
        self.assertIn("differs from outline", self.problems(log_text("S01", "Other")))
        self.assertIn("heading must be", self.problems(log_text("S02", "Batch 1")))
        self.assertIn("Movement", self.problems(t.replace("Alpha counts, Beta refuses, Alpha gives way over batch 1.", "")))

    def test_heuristics_warn_rather_than_block(self):
        t = log_text("S01", "Batch 1", Background="I was blamed.", Mirror="One. Two. Three.")
        self.assertEqual(self.problems(t), "")
        warned = self.problems(t, "warn")
        self.assertIn("Background should be third person", warned)
        self.assertIn("about 3 sentences", warned)


class Prose(Base):
    def test_first_person_only_counts_outside_dialogue(self):
        rel = self.prose("S01")
        ok = "# S01 — Batch 1\n\n“I will,” said Beta. \"My desk.\" 'I won't,' she said. It was Alpha's."
        self.P.write(rel, ok)
        self.assertEqual(validation.check_prose(self.P, "S01"), [])
        self.P.write(rel, ok + "\n\nI counted. She noticed the scoresheet.\n\n## Double Down")
        msgs = " ".join(f["msg"] for f in validation.check_prose(self.P, "S01"))
        for expected in ("first person", "She noticed", "Tallysheet", "Logic Log label"):
            self.assertIn(expected, msgs)

    def test_unchanged_files_are_not_revalidated(self):
        validation.run(self.P, "prose")
        n = self.P.metric["validations"]
        validation.run(self.P, "prose")
        self.assertEqual(self.P.metric["validations"], n)
        self.edit(self.prose("S02"), "dry", "wet")
        validation.run(self.P, "prose")
        self.assertEqual(self.P.metric["validations"], n + 1)


class Scenes(Base):
    def test_ids(self):
        self.assertEqual([scene_id(x) for x in ("1", "S1", "s001", "Scene 12", "S120")],
                         ["S01", "S01", "S01", "S12", "S120"])
        with self.assertRaises(Refused):
            scene_id("twelve")

    def test_insert_keeps_ids_and_changes_neighbours(self):
        s = outline.create(self.P, "Between", "Part 1", after="S01", pov="alpha")
        self.assertEqual((s["id"], s["pos"]), ("S04", 2))
        n = outline.neighbours(self.P, "S02")
        self.assertEqual((n["prev"]["id"], n["next"]["id"]), ("S04", "S03"))

    def test_rename_and_move_keep_files_and_approval(self):
        outline.relocate(self.P, "S01", title="What? A: Title")
        self.assertEqual(self.prose("S01"), "Manuscripts/Part 1/S01 - What A Title.md")
        self.assertEqual(deps.status(self.P, "log:S01"), "approved")
        outline.relocate(self.P, "S01", part="Part 2")
        self.assertEqual([s["id"] for s in outline.scenes(self.P)], ["S02", "S03", "S01"])
        self.assertTrue(self.P.path("Logic Logs/Part 2/S01 - What A Title.md").is_file())
        self.assertFalse([f for f in validation.check_files(self.P) if f["level"] == "error"])

    def test_pov_chain_skips_other_povs_and_follows_override(self):
        s = outline.create(self.P, "Other", "Part 1", after="S02", pov="beta")
        self.assertEqual(outline.neighbours(self.P, "S03")["prev_pov"]["id"], "S02")
        self.assertEqual(outline.neighbours(self.P, "S03")["prev"]["id"], s["id"])
        self.edit(OUTLINE, "- Day: 3", "- Day: 3\n- Follows: S01")
        self.assertEqual(outline.neighbours(self.P, "S03")["prev_pov"]["id"], "S01")

    def test_bad_dependencies(self):
        self.edit(OUTLINE, "- Day: 1\n", "- Day: 1\n- Follows: S03, S77\n")
        msgs = " ".join(f["msg"] for f in deps.scene_order_issues(self.P))
        self.assertIn("comes later", msgs)
        self.assertIn("does not exist", msgs)

    def test_orphans_and_duplicates(self):
        self.P.write("Manuscripts/Part 1/S09 - Ghost.md", "# S09 — Ghost\n\nx")
        self.P.write("Characters/Copy.md", "---\nid: alpha\n---\n# Copy\n\nx")
        indexing.refresh(self.P)
        msgs = " ".join(f["msg"] for f in validation.check_files(self.P))
        self.assertIn("not in the outline", msgs)
        self.assertIn("used by 2 documents", msgs)


class Staleness(Base):
    def test_realization_change_reaches_the_next_scene_only(self):
        self.edit(self.log("S01"), "cost me less than hiding did", "cost me more")
        st = deps.stale(self.P)
        self.assertEqual(set(st["direct"]), {"log:S02", "prose:S01", "state:S01"})
        self.assertEqual(st["direct"]["log:S02"], ["log:S01#Realization"])
        self.assertIn("prose:S02", st["indirect"])

    def test_other_beats_do_not_stale_the_next_scene(self):
        self.edit(self.log("S01"), "covering the batch 1 figures", "over the figures")
        self.assertNotIn("log:S02", deps.stale(self.P)["direct"])

    def test_foundations_flag_logs_and_reapproval_clears(self):
        prose = self.P.text(self.prose("S01"))
        self.edit(THIRD_RAIL, "## Protagonist's Deep Desire", "## Protagonist's Deep Desire\n\nNew.")
        self.assertEqual({k for k in deps.stale(self.P)["direct"]}, {"log:S01", "log:S02", "log:S03"})
        self.assertEqual(self.P.text(self.prose("S01")), prose)
        deps.approve(self.P, "S01", "still right")
        self.assertNotIn("log:S01", deps.stale(self.P)["direct"])

    def test_formatting_comments_and_thread_movements_do_not_count(self):
        self.edit(THIRD_RAIL, "# Third Rail\n", "# Third Rail\n\n\n<!-- note -->\n")
        memory.move_thread(self.P, "count", "S01", "opens", "a miscount")
        indexing.refresh(self.P)
        self.assertEqual(deps.stale(self.P)["direct"], {})


class Retrieval(Base):
    scenes = 8

    def test_pack_is_selective(self):
        p = context.build(self.P, "prose", "S04")
        text = context.render(self.P, p)
        for needed in ("batch 4 alone", "Counts things", "Tallysheet", "help with batch 3 cost",
                       "count batch 5 twice", "# Emotional state", "The last line of batch 3", "desk 3", "Past tense"):
            self.assertIn(needed, text)
        for unneeded in ("Extra3", "Vellgate", "Alpha counted batch 7", "## Formative History"):
            self.assertNotIn(unneeded, text)
        total = sum(len(f.read_text("utf-8")) for f in self.P.root.rglob("*.md") if ".snapshots" not in f.parts)
        self.assertLess(len(text), total / 5)

    def test_log_pack_contains_psychology_and_cause(self):
        text = context.render(self.P, context.build(self.P, "log", "S04"))
        for needed in ("Third Rail", "### Misbelief", "Previous Realization", "Character arc"):
            self.assertIn(needed, text)

    def test_budget_never_hides_critical_context(self):
        p = context.build(self.P, "prose", "S04", budget=50)
        text = context.render(self.P, p)
        self.assertTrue(p["over"])
        self.assertIn("OVER BUDGET", text)
        self.assertIn("Breaking Point", text)
        self.assertTrue(p["omitted"])
        self.assertIn("OMITTED", text)

    def test_missing_context_is_reported(self):
        self.P.path("Style/Voice Profiles/alpha.md").unlink()
        indexing.refresh(self.P)
        self.assertTrue(any("voice profile" in m for m in context.build(self.P, "prose", "S04")["missing"]))

    def test_cache_hits_then_invalidates_on_relevant_change(self):
        self.assertEqual(context.build(self.P, "prose", "S04")["cache"], "miss")
        first = context.build(self.P, "prose", "S04")
        self.assertEqual(first["cache"], "hit")
        self.edit(CONVENTIONS, "Past tense", "Present tense")
        again = context.build(self.P, "prose", "S04")
        self.assertEqual(again["cache"], "miss")
        self.assertNotEqual(first["id"], again["id"])
        delta = context.render(self.P, again, since=first["id"])
        self.assertIn("Present tense", delta)
        self.assertNotIn("Counts things", delta)

    def test_cache_sees_new_files_and_approvals(self):
        context.build(self.P, "prose", "S04")
        self.P.write("Worldbuilding/Magic/Desk.md", "---\nname: Desk\n---\n# Desk\n\n## Essentials\n\nNew rule about desks.")
        indexing.refresh(self.P)
        p = context.build(self.P, "prose", "S04")
        self.assertEqual(p["cache"], "miss")
        self.assertIn("New rule about desks", context.render(self.P, p))
        deps.approve(self.P, "Worldbuilding/Magic/Desk.md", "ok")
        self.assertEqual(context.build(self.P, "prose", "S04")["cache"], "miss")

    def test_unchanged_pack_costs_one_line(self):
        p = context.build(self.P, "prose", "S04")
        self.assertLess(len(context.render(self.P, p, since=p["id"])), 120)

    def test_duplicates_are_removed(self):
        line = "A repeated paragraph that is comfortably longer than forty characters."
        self.edit("Memory/Scene States/S04.md", "## Staging\n\n", f"## Staging\n\n{line}\n\n")
        self.edit("Worldbuilding/Locations/Office One.md", "## Essentials\n\n", f"## Essentials\n\n{line}\n\n")
        p = context.build(self.P, "prose", "S04")
        self.assertEqual(context.render(self.P, p).count(line), 1)
        self.assertGreaterEqual(p["dedup_chars"], len(line))

    def test_every_task_builds(self):
        for task, target in (("story", None), ("character", "alpha"), ("character", "nobody"), ("log", "S04"),
                             ("log-revise", "S04"), ("prose", "S04"), ("prose-revise", "S04"), ("audit", "S02")):
            self.assertTrue(context.render(self.P, context.build(self.P, task, target)))

    def test_relationships_match_the_named_character_only(self):
        rows = "- **Beta Test** — owes a desk\n- **The Testers** — Beta Test's rivals"
        path = "Characters/Alpha Test.md"
        text = self.P.text(path)
        self.P.write(path, text[:text.index("## Relationships")] + "## Relationships\n\n" + rows)
        indexing.refresh(self.P)
        text = context.render(self.P, context.build(self.P, "log", "S04"))
        self.assertIn("owes a desk", text)
        self.assertNotIn("The Testers", text)

    def test_surgical_pack_points_at_the_passage(self):
        p = context.build(self.P, "surgical", "S04", match="the last line of batch")
        n = int(p["targets"][0].split("target line ")[1].split(":")[0])
        self.assertIn("The last line of batch 4", self.P.text(self.prose("S04")).split("\n")[n - 1])
        self.assertLess(p["est_tokens"], context.build(self.P, "prose-revise", "S04")["est_tokens"] / 2)
        with self.assertRaises(Refused):
            context.build(self.P, "surgical", "S04", match="not present")

    def test_lookup_by_id_beat_and_search(self):
        self.assertIn("batch 4 cost", indexing.get(self.P, "S4#Realization")[1])
        self.assertIn("fear", indexing.get(self.P, "Alpha Test#Fear")[1])
        self.assertEqual(indexing.find(self.P, "nobody uses")[0]["ref"], "Worldbuilding/Glossary.md#Glossary")
        with self.assertRaisesRegex(Refused, "Sections:"):
            indexing.get(self.P, "alpha#Nope")

    def test_index_is_rebuildable_even_when_damaged(self):
        before = indexing.find(self.P, "desks")
        self.P.db.close()
        self.P.db = None
        (self.P.root / ".engine" / "index.sqlite").write_bytes(b"garbage" * 200)
        indexing.refresh(self.P)
        self.assertEqual(indexing.find(self.P, "desks"), before)

    def test_works_offline(self):
        with mock.patch.object(socket, "socket", side_effect=AssertionError("network used")):
            context.build(self.P, "prose", "S05")
            validation.run(self.P, force=True)
            compilation.compile_manuscript(self.P)


class Memory(Base):
    def test_state_is_folded_in_story_order(self):
        self.assertNotIn(("knows", "batch-2"), states.fold(self.P, "alpha", "S02"))
        self.assertIn(("knows", "batch-2"), states.fold(self.P, "alpha", "S02", after=True))
        self.assertEqual(states.fold(self.P, "alpha")[("location", "")][0], "desk 3")

    def test_flashback_state_precedes_the_present(self):
        self.edit(OUTLINE, "- Day: 3", "- Day: -100\n- Flashback: yes")
        self.assertNotIn(("knows", "batch-1"), states.fold(self.P, "alpha", "S03"))
        self.assertIn(("knows", "batch-3"), states.fold(self.P, "alpha", "S01"))
        self.assertEqual(memory.check_timeline(self.P), [])

    def test_knowledge_closes_ignorance_and_dash_ends(self):
        states.record(self.P, "start", "alpha", "- ignorant[error]: Beta erred\n- possesses[key]: a key")
        indexing.refresh(self.P)
        states.record(self.P, "S01", "alpha", "- knows[error]: Beta erred\n- possesses[key]: -")
        indexing.refresh(self.P)
        st = states.fold(self.P, "alpha", "S02")
        self.assertIn(("knows", "error"), st)
        self.assertNotIn(("ignorant", "error"), st)
        self.assertNotIn(("possesses", "key"), st)
        self.assertEqual(len(states.who_knows(self.P, "error")), 2)

    def test_state_requires_approved_scene_and_valid_lines(self):
        for body in ("- nonsense[x]: y", "- knows: no key", "free text"):
            with self.assertRaises(Refused):
                states.record(self.P, "S01", "alpha", body)
        self.edit(self.log("S01"), "lose the desk", "keep it")
        with self.assertRaises(Refused):
            states.record(self.P, "S01", "alpha", "- emotion: calm")

    def test_subjective_belief_is_labelled(self):
        states.record(self.P, "S01", "alpha", "- believes[trust]: Beta lies\n- knows[fact]: it rained")
        out = states.render(states.fold(self.P, "alpha", "S01", True))
        self.assertIn("believes[trust] (subjective)", out)
        self.assertNotIn("knows[fact] (subjective)", out)

    def test_dead_characters_do_not_reappear(self):
        states.record(self.P, "S01", "beta", "- status: dead")
        indexing.refresh(self.P)
        self.assertTrue(any("beta appears but is dead" in f["msg"] for f in states.check(self.P)))

    def test_timeline(self):
        self.edit(OUTLINE, "- Day: 2", "- Day: 0")
        self.assertTrue(any("precedes S01" in f["msg"] for f in memory.check_timeline(self.P)))
        self.edit(OUTLINE, "- Location: office-one\n- Day: 0", "- Location: elsewhere\n- Day: 1")
        self.assertTrue(any("also at office-one" in f["msg"] for f in memory.check_timeline(self.P)))

    def test_threads(self):
        self.assertEqual(memory.threads(self.P)[0]["status"], "planned")
        memory.move_thread(self.P, "count", "S01", "opens", "short batch")
        memory.move_thread(self.P, "count", "S03", "resolves", "found")
        self.assertEqual(memory.threads(self.P)[0]["status"], "resolved")
        self.assertEqual(memory.threads(self.P, "S03")[0]["status"], "open")

    def test_proposals_never_become_canon_by_themselves(self):
        canon = self.P.text("Worldbuilding/Magic/Rule 1.md")
        memory.propose(self.P, "Desks hum", "Worldbuilding/Magic/Rule 1.md", "S02", "Every desk hums.")
        indexing.refresh(self.P)
        text = context.render(self.P, context.build(self.P, "prose", "S02"))
        self.assertIn("P001 (Desks hum) is NOT canon", text)
        self.assertNotIn("Every desk hums", text)
        self.assertIn("PROPOSAL", deps.file_status(self.P, "Proposals/P001 - Desks hum.md"))
        with self.assertRaises(Refused):
            memory.decide(self.P, "P001", "applied", "")
        memory.decide(self.P, "P001", "approved", "yes")
        self.assertEqual(self.P.text("Worldbuilding/Magic/Rule 1.md"), canon)


class Compile(Base):
    def test_order_follows_the_outline_not_ids(self):
        outline.relocate(self.P, "S03", before="S01")
        r = compilation.compile_manuscript(self.P)
        text = self.P.text(r["path"])
        at = [text.index(f"Alpha counted batch {i}.") for i in (3, 1, 2)]
        self.assertEqual(at, sorted(at))
        self.assertNotIn("S01", text)
        self.assertNotIn("Double Down", text)
        self.assertEqual(text.count("* * *"), 2)

    def test_reports_missing_and_skips_cut(self):
        self.P.path(self.prose("S02")).unlink()
        self.edit(OUTLINE, "- Day: 3", "- Day: 3\n- Status: cut")
        r = compilation.compile_manuscript(self.P)
        self.assertEqual((r["scenes"], r["missing"]), (1, ["S02"]))


class CommandLine(Base):
    def test_author_workflow_end_to_end(self):
        code, out = self.cli("scene", "new", "Fresh Batch", "--pov", "alpha", "--day", "4")
        self.assertEqual(code, 0)
        self.assertIn("S04", out)
        self.assertIn("part: Part 1", out)
        self.assertEqual(self.cli("pack", "prose", "S04")[0], 3)
        (self.P.root / "Logic Logs/Part 1/S04 - Fresh Batch.md").write_text(log_text("S04", "Fresh Batch", 4), "utf-8")
        self.assertEqual(self.cli("check", "log", "S04")[0], 0)
        self.assertEqual(self.cli("approve", "S04", "--note", "yes")[0], 0)
        self.assertEqual(self.cli("pack", "prose", "S04")[0], 0)
        (self.P.root / "Manuscripts/Part 1/S04 - Fresh Batch.md").write_text("# S04 — Fresh Batch\n\nDone.", "utf-8")
        self.assertEqual(self.cli("record", "S04")[0], 0)
        self.assertEqual(self.cli("state", "alpha", "--set", "S04", stdin="- emotion: naïve – calm\n")[0], 0)
        self.assertIn("naïve – calm", self.cli("state", "alpha")[1])
        self.assertEqual(self.cli("propose", "A thing", "--source", "S04", stdin="Body")[0], 0)
        self.assertIn("P001", self.cli("proposal", "list")[1])
        self.assertIn("scenes: 4", self.cli("compile")[1])
        self.assertIn("nothing stale", self.cli("stale")[1])
        for args in (["status"], ["scene", "list"], ["scene", "show", "4"], ["chain", "S03", "S04"], ["threads"],
                     ["timeline"], ["stats"], ["stats", "--inefficiency"], ["index", "--rebuild"],
                     ["find", "desk"], ["get", "S04#Ouch"], ["knows", "batch-1"], ["passage", "S04", "--para", "-1"],
                     ["history", "S04"], ["template", "character"], ["--json", "scene", "show", "S04"]):
            code, out = self.cli(*args)
            self.assertEqual((code, bool(out.strip())), (0, True), args)

    def test_errors_are_short_and_nonzero(self):
        for args, want in ((["scene", "show", "S99"], 3), (["get", "nothing"], 3)):
            code, out = self.cli(*args)
            self.assertEqual(code, want)
            self.assertTrue(out.startswith("REFUSED") and len(out) < 200)

    def test_init_creates_blank_project_without_overwriting(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "Second Novel"
            self.assertEqual(self.cli("init", "--dest", str(dest), "--title", "Second")[0], 0)
            N = Project(dest)
            self.assertIn("title: Second", N.text("Story Foundations/Story Premise.md"))
            N.write(THIRD_RAIL, "# Third Rail\n\nAuthor text")
            r = subprocess.run([sys.executable, str(dest / "Engine"), "init"], capture_output=True, encoding="utf-8")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("Author text", N.text(THIRD_RAIL))
            indexing.refresh(N)
            self.assertEqual(validation.run(N), [])
            self.assertEqual(outline.scenes(N), [])
            N.db.close()


class Monitoring(Base):
    def test_usage_reads_counts_only_and_deduplicates(self):
        t = Path(self.tmp.name) / "session.jsonl"
        row = lambda i, n: json.dumps({"message": {"id": i, "content": "SECRET", "usage": {"output_tokens": n}}})
        t.write_text("\n".join([row("a", 1), row("a", 5), row("b", 2), "broken"]), "utf-8")
        with mock.patch.object(monitoring, "transcripts", return_value=[t]):
            u = monitoring.usage(self.P)
        self.assertEqual((u["requests"], u["output_tokens"]), (2, 7))
        self.assertNotIn("SECRET", repr(u))

    def test_bench_reports_estimates(self):
        with contextlib.redirect_stdout(io.StringIO()):
            rows = monitoring.bench(self.P, "S02", ENGINE.parent)
        self.assertGreaterEqual(len(rows), 4)
        self.assertLess(rows[3][1], rows[2][1])


if __name__ == "__main__":
    unittest.main()
