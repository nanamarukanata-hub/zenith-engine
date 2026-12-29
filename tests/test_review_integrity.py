"""2026-12-29 review: failure injection and replay regressions."""
from unittest import mock

from tests.test_store import Base, Work, ZenithError, accept, adopt, put, retcon, revoke, save, tampered
from tests.test_rp import Room, turn
from zenith_engine.store import rights
from zenith_engine.store.journal import Journal


class Integrity(Base):
    def accepted(self, **kw):
        self.card(length=[5, 80], **kw)
        put(self.work, "s", "朝倉は鍵を渡した。")
        self.assertTrue(accept(self.work, "s")["accepted"])

    def snapshot(self):
        return {p.relative_to(self.root): p.read_bytes() for p in self.root.rglob("*") if p.is_file()}

    def broken(self):
        self.accepted()
        retcon(self.work, "k", [4, 1], [], "test")
        path = self.work.journal.path
        path.write_bytes(path.read_bytes().replace(b'"by":"ai"', b'"by":"human"'))
        self.work = Work(self.root)
        self.assertEqual(self.work.journal.broken, 2)

    def test_broken_journal_accept_preserves_files(self):
        self.broken()
        put(self.work, "s", "朝倉は鍵を渡した。波が寄せた。")
        before = self.snapshot()
        with self.assertRaises(ZenithError):
            accept(self.work, "s")
        self.assertEqual(before, self.snapshot())

    def test_broken_journal_adopt_preserves_files(self):
        self.broken()
        path = self.root / "plan/proposals/new.json"
        save(path, {"facts": [{"id": "rain", "text": "雨だ。"}]})
        before = self.snapshot()
        with self.assertRaises(ZenithError):
            adopt(self.work, path)
        self.assertEqual(before, self.snapshot())
        self.assertNotIn("rain", Work(self.root).facts)

    def test_rights_failure_after_write_restores_revision(self):
        self.accepted()
        put(self.work, "s", "朝倉は鍵を渡した。波が寄せた。")
        before = self.snapshot()
        original = rights.record

        def fail(*args, **kwargs):
            original(*args, **kwargs)
            raise OSError("injected")

        with mock.patch.object(rights, "record", side_effect=fail):
            with self.assertRaises(OSError):
                accept(self.work, "s")
        self.assertEqual(before, self.snapshot())
        self.assertEqual(self.work.journal.rows, Work(self.root).journal.rows)
        self.assertEqual(tampered(self.work), [])
        self.assertTrue(accept(self.work, "s")["accepted"])

    def test_adopt_journal_failure_after_write_restores_proposal(self):
        path = self.root / "plan/proposals/new.json"
        save(path, {"facts": [{"id": "rain", "text": "雨だ。"}]})
        before = self.snapshot()
        original = Journal.add

        def fail(journal, *args, **kwargs):
            original(journal, *args, **kwargs)
            raise OSError("injected")

        with mock.patch.object(Journal, "add", fail):
            with self.assertRaises(OSError):
                adopt(self.work, path)
        self.assertEqual(before, self.snapshot())
        self.assertNotIn("rain", Work(self.root).facts)

    def test_first_accept_failure_leaves_no_new_files(self):
        self.card(length=[5, 80])
        put(self.work, "s", "朝倉は鍵を渡した。")
        before = self.snapshot()
        with mock.patch.object(rights, "record", side_effect=OSError("injected")):
            with self.assertRaises(OSError):
                accept(self.work, "s")
        self.assertEqual(before, self.snapshot())

    def test_revoke_invisible_branch_rejected(self):
        self.accepted(at=[7, 1])
        save(self.root / "zenith.json", dict(self.work.config, branch="rescue"))
        work = Work(self.root)
        before = self.snapshot()
        with self.assertRaises(ZenithError):
            revoke(work, "s", "別の分岐")
        self.assertEqual(before, self.snapshot())

    def test_revoke_inherited_scene_only_in_current_branch(self):
        self.accepted(at=[5, 1])
        save(self.root / "zenith.json", dict(self.work.config, branch="rescue"))
        work = Work(self.root)
        revoke(work, "s", "IFのみ取り消す")
        self.assertEqual([r["id"] for r in work.journal.live(work.lineage("main"))], ["s"])
        self.assertEqual(work.journal.live(work.lineage()), [])
        with self.assertRaises(ZenithError):
            revoke(work, "s", "二重取り消し")


class Proposal(Room):
    def test_new_fact_after_undo_has_distinct_id(self):
        reply = "　凪は帳面を閉じた。\n「ありがとうございます」"
        self.assertTrue(self.say("「直すよ」", reply, new=["港は晴れ。"])["kept"])
        first = turn.propose(self.made)
        old = adopt(self.made.work, first["file"])["adopted"]["facts"][0]
        self.made.undo()
        self.made = self.again()
        self.assertTrue(self.say("「直すよ」", reply, new=["港は雨。"])["kept"])
        second = turn.propose(self.made)
        new = adopt(self.made.work, second["file"])["adopted"]["facts"][0]
        self.assertNotEqual(old, new)
        self.assertEqual(Work(self.root).facts[new]["text"], "港は雨。")
        with self.assertRaises(ZenithError):
            turn.propose(self.made)
