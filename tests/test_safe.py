"""書いている途中で落ちても、何人で書いても、作品が壊れないこと。前の結果を使い回す計算が、初めから積んだ時と同じになること。"""
import random
import subprocess
import sys
import threading

from tests.test_store import Base, ROOT, Work, ZenithError, adopt, fold, put, retcon, save, tampered
from zenith_engine.check.habit import SKIP, SKIPS
from zenith_engine.store.transaction import UNDO, exclusive

SCRIPTS = ROOT / "skills/zenith-engine/scripts"
# n 番目のファイル操作の直前で、片付けをさせずに終わる。
CHILD = """
import os, sys
sys.path[:0] = [{scripts!r}]
from zenith_engine.store import Work
from zenith_engine.store.commit import accept, adopt
from zenith_engine.check import standing
import zenith_engine.store.rights, base64
work, left = Work({root!r}), [{n}]
if {what!r} == "accept":
    standing(work, work.card("s"), "x")
def count(event, args):
    if event in ("os.rename", "os.remove") or event == "open" and isinstance(args[1], str) and set(args[1]) & set("wa+x") or event == "open" and args[1] is None and args[2] & (os.O_WRONLY | os.O_RDWR):
        left[0] -= 1
        if left[0] < 0:
            os._exit(9)
sys.addaudithook(count)
accept(work, "s") if {what!r} == "accept" else adopt(work, {root!r} + "/plan/proposals/new.json")
os._exit(0)
"""


def python(code):
    return subprocess.run([sys.executable, "-c", code], capture_output=True, encoding="utf-8", timeout=60, cwd=ROOT)


class Crash(Base):
    def files(self):
        return {p.relative_to(self.root).as_posix(): p.read_bytes() for p in self.root.rglob("*") if p.is_file() and not p.name.startswith(".zenith-")}

    def crash_everywhere(self, what, ready):
        """どの瞬間に落ちても、次に開いた時は、始める前か、終わった後のどちらか。"""
        before, seen, n = None, set(), 0
        while True:
            before = before or self.files()
            for p in self.root.rglob("*"):
                if p.is_file() and p.relative_to(self.root).as_posix() not in before:
                    p.unlink()
            for name, data in before.items():
                (self.root / name).write_bytes(data)
            run = python(CHILD.format(scripts=str(SCRIPTS), root=self.root.as_posix(), n=n, what=what))
            self.assertIn(run.returncode, (0, 9), run.stderr)
            work = Work(self.root)
            self.assertFalse((self.root / UNDO).exists())
            self.assertIsNone(work.journal.broken)
            self.assertEqual(tampered(work), [])
            state = ready(work)
            if not state:
                self.assertEqual(self.files(), before, f"{n} 番目で落ちた後に、元へ戻っていない")
            seen.add(state)
            if run.returncode == 0:
                self.assertTrue(state)
                break
            n += 1
        self.assertGreaterEqual(n, 5)
        self.assertEqual(seen, {True, False})

    def test_accept_is_all_or_nothing(self):
        self.card(length=[5, 80])
        put(self.work, "s", "朝倉は鍵を渡した。")
        self.crash_everywhere("accept", lambda w: any(r["op"] == "accept" for r in w.journal.rows) and (w.root / "accepted/s.txt").is_file() and (w.root / "rights.jsonl").is_file())

    def test_adopt_is_all_or_nothing(self):
        save(self.root / "plan/proposals/new.json", {"facts": [{"id": "rain", "text": "雨だ。"}], "people": {"d": {"name": "土門"}}})
        self.crash_everywhere("adopt", lambda w: "rain" in w.facts and "d" in w.people and (w.root / "plan/proposals/done/new.json").is_file() and not (w.root / "plan/proposals/new.json").exists())


class Together(Base):
    def test_many_writers(self):
        self.card(length=[5, 80])
        code = (f"import sys; sys.path[:0] = [{str(SCRIPTS)!r}]\n"
                "from zenith_engine.store import Work\nfrom zenith_engine.store.commit import put, retcon\n"
                f"for i in range(4):\n    w = Work({str(self.root)!r}); put(w, 's', f'{{sys.argv[1]}}の{{i}}'); retcon(w, f'r{{sys.argv[1]}}{{i}}', [4, 1], [], 'x')\n")
        runs = [subprocess.Popen([sys.executable, "-c", code, str(k)], stderr=subprocess.PIPE, encoding="utf-8") for k in range(5)]
        for run in runs:
            _, err = run.communicate(timeout=60)
            self.assertEqual(run.returncode, 0, err)
        work = Work(self.root)
        self.assertIsNone(work.journal.broken)
        self.assertEqual(len(work.journal.rows), 20)
        self.assertEqual(len({p.read_text(encoding="utf-8") for p in (self.root / "drafts").glob("s.r*.txt")}), 20)

    def test_waiting_writer_sees_what_happened(self):
        """待っている間に正本が変わったら、読み直してから書く。"""
        slow = Work(self.root)
        save(self.root / "plan/proposals/new.json", {"facts": [{"id": "rain", "text": "雨だ。"}]})
        adopt(self.work, self.root / "plan/proposals/new.json")
        self.assertNotIn("rain", slow.facts)
        retcon(slow, "k", [4, 1], [], "訂正")
        self.assertIn("rain", slow.facts)
        self.assertEqual([r["n"] for r in Work(self.root).journal.rows], [1, 2])

    def test_busy_work_says_so(self):
        inside, done = threading.Event(), threading.Event()

        def hold():
            with exclusive(self.root):
                inside.set()
                done.wait(20)

        other = threading.Thread(target=hold)
        other.start()
        inside.wait(20)
        try:
            with self.assertRaisesRegex(ZenithError, "書き込んでいる"), exclusive(self.root, wait=0.1):
                pass
            self.assertEqual(Work(self.root).config["title"], "試し")        # 読むのは待たない
        finally:
            done.set()
            other.join()


class Continued(Base):
    def test_folding_on_equals_folding_afresh(self):
        """場面を順に見ても、飛び飛びに見ても、回想や取り消しが挟まっても、初めから積んだ状態と同じ。"""
        r = random.Random(3)
        for n in range(1, 25):
            rows = [r.choice([{"set": "a.place", "to": r.choice("東西南北")}, {"know": "killer", "who": ["a", "reader"]}, {"believe": "letter", "who": ["a", "reader"], "as": "本物だ", "kind": "mistake"},
                              {"thread": "watch", "act": r.choice(["plant", "touch", "pay"])}, {"stock": "key", "by": -1}, {"use": ["sea"]}]) for _ in range(3)]
            self.event(f"e{n}", [n, 1], rows, time=f"D{r.choice([n, n, n, r.randint(1, 24)])}", **({"branch": "rescue"} if n > 6 and n % 5 == 0 else {}))
        one = Work(self.root)
        for n in [*range(1, 26), *r.sample(range(1, 26), 25)]:
            for branch in ("main", "rescue"):
                kept = fold(one, [n, 1], branch=branch)
                self.assertEqual(kept, fold(Work(self.root), [n, 1], branch=branch), (n, branch))
                kept.knows["a"].clear()         # 受け取った側が書き換えても、次に響かない
                kept.threads["watch"]["touched"].append("x")

    def test_skipped_marks(self):
        self.assertEqual(SKIP, {c for c in map(chr, range(0x10000)) if SKIPS.match(c)})
