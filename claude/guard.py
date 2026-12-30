"""作品を守るフック。zenith.json の無い場所では、何もしない。

start  作品の現在地を、会話の始めに伝える。
tool   正本・確定稿・記録への直接の書き込みを断り、確定の前に作者へ確かめる。読むだけの zenith のコマンドは通す。
       役（zenith-engine:writer など）には、机の上の票だけを読ませる。
"""
import json
import os
from pathlib import Path
import re
import subprocess
import sys

PYTHON = "python" if os.name == "nt" else "python3"       # 公式の導入法で入れた Windows に、python3 は無い
KEPT = ("canon", "accepted", "journal.jsonl", "rights.jsonl")
ROLES = ("architect", "writer", "reviser", "verifier", "reader", "judge")
DECIDE = re.compile(r"\bzenith(?:\.py)?[\"']?\s(?:[^|;&\n]*\s)?(accept|adopt|retcon|revoke)\b")
ENTRY = Path(__file__).resolve().parents[1] / "skills/zenith-engine/scripts/zenith.py"
# 作品フォルダの中を読むか、机に票を置くだけのコマンド。このプラグインの zenith.py を呼ぶ時だけ通す。ほかの命令や置き換えが続くものは含めない。
PLAIN = re.compile(r"(?:cd [^\s;&|$`<>\"'\\()]+ && )?(?:python3?|py -3) (?:\"(?P<quoted>[^\"$`\\]+)\"|(?P<bare>[^\s;&|$`<>\"'\\()]+))(?: --work [^\s;&|$`<>\"'\\()]+)?"
                   r" (?:status|next|take|state|threads|habit(?= --json$|$)|recall|gap|check|keep|ticket)(?: [^;&|$`<>\\()\n]*)?")
TOUCH = re.compile(r">|\b(?:tee|mv|cp|rm|sed\s+-i|perl\s+-\w*i|truncate|dd|python3?|node|Set-Content|Add-Content|Out-File|Remove-Item|Move-Item|Copy-Item)\b")


def work_of(path):
    for folder in (path, *path.parents):
        if (folder / "zenith.json").is_file():
            return folder
    return None


def verdict(data):
    """(決定, 理由)。何も言うことが無ければ None。"""
    given, cwd = data.get("tool_input") or {}, Path(data.get("cwd") or ".")
    name, agent = data.get("tool_name", ""), str(data.get("agent_type") or "")
    role = agent.split(":", 1)[1] if agent.startswith("zenith-engine:") else None
    if name in ("Bash", "PowerShell"):
        command = str(given.get("command", ""))
        if role in ROLES:
            return "deny", "役は、机の票を読み、返事を書くだけ。コマンドは動かさない"
        found = DECIDE.search(command)
        if found:
            return "ask", {"accept": "稿を確定し、この場面の出来事を作品の歴史に加えます。", "adopt": "提案を、作品の正本に加えます。",
                           "retcon": "すでに確定した事実を、さかのぼって変えます。", "revoke": "確定を取り消します。"}[found[1]]
        plain = name == "Bash" and "--file" not in command and PLAIN.fullmatch(command.strip())
        if plain and Path(plain["quoted"] or plain["bare"]).is_absolute() and Path(plain["quoted"] or plain["bare"]).resolve() == ENTRY:
            return "allow", "作品の状態を読むか、机に票を置くだけ"
        if work_of(cwd) and TOUCH.search(command) and re.search(r"(?:^|[\s\"'/=>])(?:canon/|accepted/|journal\.jsonl|rights\.jsonl)", command):
            return "ask", "正本か確定稿に触れるコマンドです。変更は `zenith adopt` か `zenith accept` を通すと、記録が残ります。"
        return None
    target = given.get("file_path") or given.get("notebook_path") or given.get("path")
    path = Path(target) if target else cwd
    path = (path if path.is_absolute() else cwd / path).resolve()
    work = work_of(path)
    if role in ROLES:
        desk = work and work / "desk"
        inside = desk and path.is_relative_to(desk) and "done" not in path.relative_to(desk).parts
        if name == "Read" and inside or name == "Write" and inside and ".answer." in path.name:
            return None
        return "deny", "この役が読めるのは desk/ の票だけ、書けるのは desk/ の返事（.answer.txt か .answer.json）だけ"
    if work and name in ("Write", "Edit", "MultiEdit", "NotebookEdit") and path != work and path.relative_to(work).parts[0] in KEPT:
        return "deny", ("正本と確定稿は、直接書き換えない。正本は plan/proposals/ に提案の JSON を置いて `zenith adopt`、本文は `zenith accept`。"
                        "作者が自分で canon/ を直した時は `zenith adopt --seal`")
    return None


def start(cwd):
    here = Path(cwd).resolve()
    works = [w for w in [work_of(here)] if w] or sorted(p.parent for p in here.glob("*/zenith.json"))[:3]
    for work in works:
        run = subprocess.run([sys.executable, str(ENTRY), "--work", str(work), "status"], capture_output=True, encoding="utf-8", timeout=15)
        print(f"ZENITH の作品がある：{work}\n{(run.stdout or run.stderr).strip()}")
    if works:
        print(f'進め方は、スキル zenith-engine に従う。`zenith` は次の略：{PYTHON} "{ENTRY.as_posix()}"')


def main():
    for stream in (sys.stdin, sys.stdout):
        stream.reconfigure(encoding="utf-8")
    data = json.loads(sys.stdin.read() or "{}")
    if sys.argv[1:] == ["start"]:
        start(data.get("cwd") or ".")
        return
    found = verdict(data)
    if found:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": found[0], "permissionDecisionReason": "ZENITH：" + found[1]}}, ensure_ascii=False))


if __name__ == "__main__":
    main()
