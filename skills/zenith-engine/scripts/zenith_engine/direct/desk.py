"""机。作業票と返事を desk/ のファイルで受け渡す。

書く役に渡すのは机の上の1枚だけなので、会話をまたいでも、役が別のAIでも、知ってよいことは変わらない。
"""
from pathlib import Path
import re
import shutil

from ..base import ZenithError, read_text, require, save, write_text
from ..check import claims
from ..store import Work
from ..store.commit import drafts, number, put
from . import flow, talk
from .extract import document, prose, script

NAME = re.compile(r"(?P<scene>[A-Za-z0-9_-]+)\.r(?P<n>\d+)\.(?P<role>[a-z]+)\.md")


def answer_path(ticket, role):
    return ticket.with_name(ticket.name[:-3] + (".answer.txt" if role == "writer" else ".answer.json"))


def lay(work, move):
    """作業票を机に置く。同じ稿への同じ役の票は、1枚だけ。"""
    if move["role"] == "author":
        return move
    scene = move.get("scene", move.get("task", "card"))
    count = number(work, scene) if "scene" in move else 0
    path = work.root / "desk" / f"{scene}.r{count}.{move['role']}.md"
    answer = answer_path(path, move["role"])
    write_text(path, flow.ticket(work, move) + f"\n<!-- 返事の置き場所：{answer.name} -->\n")
    return dict(role=move["role"], scene=move.get("scene"), why=move["why"], ticket=str(path), answer=str(answer), then="zenith take")


def store(work, move, raw):
    """返事を、役に応じた場所へ保存する。確定と採用はしない。"""
    role, key = move["role"], move.get("scene")
    if role == "writer":
        return dict(draft=put(work, key, (script if work.config["form"] == "game" else prose)(raw)).name)
    if role == "talker":
        return talk.file(work, work.card(key), document(raw))
    if role == "reviser":
        return flow.patch(work, key, document(raw))
    if role == "verifier":
        result = claims.file(work, work.card(key), read_text(drafts(work, key)[-1]), document(raw))
        return dict(status=result["status"], findings=[f"{f['title']}：{f['detail'] or f['quote']}" for f in result["findings"] if f["severity"] != "note"],
                    正本に加える候補=[f["detail"] for f in result["findings"] if f["rule"] == "new_fact"])
    if role == "reader":
        return flow.impressions(work, key, document(raw))
    doc = document(raw)
    require(isinstance(doc, dict), "設計の返事がオブジェクトではない")
    if move.get("task") == "people":
        save(work.root / "plan/proposals/first.json", doc)
        return dict(proposal="first.json")
    return design(work, doc)


def design(work, doc):
    """場面カードを計画に加える。正本に無いものが要るなら、提案の採用を待つ。"""
    card, extra = doc.get("card", doc), {k: v for k, v in (doc.get("proposal") or {}).items() if v}
    require(isinstance(card, dict) and isinstance(card.get("id"), str), "設計の返事に card.id が無い")
    require(card["id"] not in work.cards, f"場面 {card['id']} はすでにある")
    if extra:
        save(work.root / f"plan/proposals/{card['id']}.json", extra)
        save(work.root / f"plan/proposals/held/{card['id']}.json", card)
        return dict(proposal=f"{card['id']}.json", held=card["id"])
    path = work.root / f"plan/{card['id']}.json"
    save(path, card)
    try:
        Work(work.root).cards  # noqa: B018
    except ZenithError:
        path.unlink()
        raise
    return dict(card=card["id"])


def take(root):
    """机の返事を全部受け取り、検査して保存する。古い稿への返事は使わない。"""
    desk, out = Path(root) / "desk", []
    for ticket in sorted(desk.glob("*.md")) if desk.is_dir() else []:
        m = NAME.fullmatch(ticket.name)
        if not m:
            continue
        role, scene = m["role"], m["scene"]
        answer = next((p for p in (answer_path(ticket, role), answer_path(ticket, "writer")) if p.is_file()), None)
        if not answer:
            continue
        work = Work(root)
        move = dict(role=role, **({"task": scene} if role == "architect" else {"scene": scene}))
        try:
            if "scene" in move:
                require(number(work, scene) == int(m["n"]), "票を出した後に稿が変わった。票を出し直す")
            result = store(work, move, read_text(answer))
        except ZenithError as error:
            out.append(dict(role=role, scene=scene, error=str(error)))
            answer.rename(answer.with_name(answer.name + ".rejected"))
            continue
        done = desk / "done"
        done.mkdir(exist_ok=True)
        for path in (ticket, answer):
            shutil.move(str(path), str(done / path.name))
        out.append(dict(role=role, scene=scene, **{k: v for k, v in result.items() if k != "scene"}))
    return out
