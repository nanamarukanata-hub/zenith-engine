"""各ツールへ入れるための定義、役とフック、スキルのフォルダだけで動くこと。"""
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/zenith-engine"
ENTRY = SKILL / "scripts/zenith.py"
sys.path.insert(0, str(SKILL / "scripts"))
from zenith_engine import __version__  # noqa: E402
from zenith_engine.base import load, save  # noqa: E402
from zenith_engine.store import create  # noqa: E402


class Guard(unittest.TestCase):
    def setUp(self):
        box = tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        self.root = Path(box.name) / "w"
        create(self.root, "試し")
        save(self.root / "canon/a.json", {"people": {"a": {"name": "朝倉"}}})

    def hook(self, what, data):
        run = subprocess.run([sys.executable, str(ROOT / "claude/guard.py"), what], input=json.dumps(data), capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(run.returncode, 0, run.stderr)
        return run.stdout

    def ask(self, name, given, **more):
        out = self.hook("tool", dict(tool_name=name, tool_input=given, cwd=str(self.root), **more))
        return json.loads(out)["hookSpecificOutput"]["permissionDecision"] if out else None

    def test_canon_and_accepted_are_kept(self):
        for target in ("canon/a.json", "accepted/s.txt", "journal.jsonl", str(self.root / "rights.jsonl"), "plan/../canon/a.json"):
            self.assertEqual(self.ask("Write", {"file_path": target}), "deny", target)
        for target in ("plan/s.json", "plan/proposals/x.json", "drafts/s.r1.txt", "/tmp/canon/a.json"):
            self.assertIsNone(self.ask("Edit", {"file_path": target}), target)

    def test_the_author_decides(self):
        for command in ("zenith accept s", 'python3 "x/zenith.py" --work . adopt p.json', f"python3 {ENTRY} revoke s", "cd w && zenith --work . retcon f"):
            self.assertEqual(self.ask("Bash", {"command": command}), "ask", command)

    def test_only_our_own_reading_commands_pass(self):
        for tail in ("status", "next --ahead 1", "--work ./w recall 弟が海に落ちた話 --at 7.1", "take", "habit", "habit --json"):
            for command in (f"python3 {ENTRY.as_posix()} {tail}", f'python3 "{ENTRY.as_posix()}" {tail}', f"cd w && python {ENTRY.as_posix()} {tail}", f'py -3 "{ENTRY.as_posix()}" {tail}'):
                self.assertEqual(self.ask("Bash", {"command": command}), "allow", command)
        for tail in ("next; echo accept", "status && rm -rf x", "recall $(id)", "status > x", "check --file /etc/passwd", "habit /etc/passwd /etc/hosts", "habit --json /etc/passwd", "put s x.txt", "run --max-calls 3", "status\nid"):
            self.assertIsNone(self.ask("Bash", {"command": f"python3 {ENTRY.as_posix()} {tail}"}), tail)
        for command in ("zenith status", "python3 zenith.py status", "python3 /tmp/zenith.py status", "x/zenith status", "cat canon/a.json", "grep accept notes.txt"):
            self.assertIsNone(self.ask("Bash", {"command": command}), command)

    def test_roles_see_only_the_desk(self):
        role = {"agent_type": "zenith-engine:writer"}
        self.assertIsNone(self.ask("Read", {"file_path": "desk/s.r0.writer.md"}, **role))
        self.assertIsNone(self.ask("Write", {"file_path": "desk/s.r0.writer.answer.txt"}, **role))
        for name, given in (("Read", {"file_path": "canon/b.json"}), ("Read", {"file_path": "desk/done/x.md"}), ("Write", {"file_path": "desk/s.r0.writer.md"}),
                            ("Write", {"file_path": "drafts/s.r1.txt"}), ("Bash", {"command": "ls"}), ("Grep", {"pattern": "x"})):
            self.assertEqual(self.ask(name, given, **role), "deny", (name, given))
        self.assertIsNone(self.ask("Read", {"file_path": "canon/b.json"}, agent_type="Explore"))

    def test_start_tells_where_we_are(self):
        said = self.hook("start", {"cwd": str(self.root)})
        self.assertIn("試し", said)
        self.assertIn(ENTRY.as_posix(), said)
        with tempfile.TemporaryDirectory() as empty:
            self.assertEqual(self.hook("start", {"cwd": empty}), "")


class Manifests(unittest.TestCase):
    def test_one_version_and_one_description(self):
        main = load(ROOT / "plugin.json")
        self.assertLessEqual(set(main), {"$schema", "name", "version", "description", "author", "homepage", "repository", "license", "keywords", "extensions"}, "1.0.0 の項目だけ")
        for name in (".claude-plugin/plugin.json", "gemini-extension.json"):
            other = load(ROOT / name)
            self.assertEqual([other[k] for k in ("name", "version", "description")], [main[k] for k in ("name", "version", "description")], name)
        self.assertEqual(main["version"], __version__)
        self.assertEqual(load(ROOT / ".claude-plugin/marketplace.json")["plugins"][0]["description"], main["description"])
        self.assertIn(f'version: "{__version__}"', (SKILL / "SKILL.md").read_text(encoding="utf-8"))
        self.assertIn(f"## {__version__}", (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"))
        self.assertEqual((ROOT / "LICENSE").read_bytes(), (SKILL / "LICENSE").read_bytes())

    def test_declared_files_exist(self):
        meta = load(ROOT / ".claude-plugin/plugin.json")
        for path in [*meta["agents"], meta["hooks"]]:
            self.assertTrue((ROOT / path).is_file(), path)
        self.assertIn("skills/zenith-engine/scripts/zenith.py", load(ROOT / "mcp.json")["mcpServers"]["zenith"]["args"][0])
        for folder in ("bin", "agents", "hooks"):
            self.assertFalse((ROOT / folder).exists(), f"{folder}/ は、ほかのツールが別の書式で読むか、claude.ai へ入らなくなる")

    def test_every_role_has_an_agent_with_the_same_limits(self):
        from zenith_engine.direct.tickets import ROLES
        files = list((ROOT / "claude/agents").glob("*.md"))
        self.assertEqual({p.stem for p in files}, set(ROLES))
        self.assertEqual({Path(p).stem for p in load(ROOT / ".claude-plugin/plugin.json")["agents"]}, set(ROLES))
        for path in files:
            head = path.read_text(encoding="utf-8").split("---")[1]
            self.assertIn(f"name: {path.stem}\n", head)
            self.assertIn("tools: Read, Write\n", head)


class Skill(unittest.TestCase):
    def test_contract(self):
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        head = text.split("---")[1]
        self.assertEqual(re.search(r"^name: (.+)$", head, re.M)[1], SKILL.name)
        self.assertLessEqual(len(re.search(r"^description: (.+)$", head, re.M)[1]), 1024)
        self.assertLess(len(text), 24000, "Hermes の目安を超えると、警告が出る")
        more = head.split("metadata:\n")[1]
        self.assertTrue(all(re.fullmatch(r'  [\w-]+: "[^"]+"', line) for line in more.splitlines()), "metadata に入れ子があると、Hermes はスキルを読まない")

    def test_guides_name_only_real_commands(self):
        from zenith_engine.cli import COMMANDS
        for path in [SKILL / "SKILL.md", *(SKILL / "references").glob("*.md"), *(SKILL / "scripts/zenith_engine/guide").glob("*.md"), *(ROOT / "claude/agents").glob("*.md")]:
            for name in re.findall(r"`zenith ([a-z]+)", path.read_text(encoding="utf-8")):
                self.assertIn(name, COMMANDS, path.name)

    def test_cited_files_exist_and_every_reference_is_cited(self):
        near = {p.name for p in (SKILL / "references").glob("*.md")} | {p.name for p in (SKILL / "scripts/zenith_engine/guide").glob("*.md")}
        for path in (SKILL / "references").glob("*.md"):
            self.assertLessEqual(set(re.findall(r"`([\w-]+\.md)`", path.read_text(encoding="utf-8"))), near, path.name)
        cited = set(re.findall(r"`((?:references|scripts)/[\w./-]+\.md)`", (SKILL / "SKILL.md").read_text(encoding="utf-8")))
        real = {p.relative_to(SKILL).as_posix() for folder in ("references", "scripts/zenith_engine/guide") for p in (SKILL / folder).glob("*.md")}
        self.assertEqual(cited, real, "SKILL.md が名指ししない資料は、写されない導入先がある")

    def test_the_folder_alone_runs(self):
        with tempfile.TemporaryDirectory() as box:
            home = Path(box) / "別の 場所"
            shutil.copytree(SKILL, home, ignore=shutil.ignore_patterns("__pycache__"))
            before = sorted(p.relative_to(home) for p in home.rglob("*"))

            def run(*args):
                return subprocess.run([sys.executable, "-I", str(home / "scripts/zenith.py"), *args], cwd=box, capture_output=True, encoding="utf-8", timeout=60)

            for args in (("new", "w", "--title", "題"), ("--work", "w", "status"), ("--help",)):
                done = run(*args)
                self.assertEqual(done.returncode, 0, done.stderr)
            self.assertEqual(sorted(p.relative_to(home) for p in home.rglob("*")), before, "動かしても、スキルのフォルダに何も増えない")


if __name__ == "__main__":
    unittest.main()
