"""正本を動かす唯一の場所。作者の承認を受けてから呼ばれる。"""
from functools import wraps
from pathlib import Path
import re

from ..base import ZenithError, digest, load, read_text, require, rows, save, swap, write_text
from . import rights
from .card import changes
from .timeline import place
from .journal import Journal
from .transaction import exclusive, rollback_files
from .work import KINDS, Work


def alone(run):
    """作品を書き換える手続き。1つずつ通し、待つ間に進んでいたら読み直してから始める。"""
    @wraps(run)
    def through(work, *args, **kwargs):
        with exclusive(work.root):
            work.catch_up()
            return run(work, *args, **kwargs)
    return through


def drafts(work, key):
    """その場面の稿を、番号順に返す。"""
    found = []
    for path in (work.root / "drafts").glob(f"{key}.r*.txt") if (work.root / "drafts").is_dir() else []:
        m = re.fullmatch(re.escape(key) + r"\.r(\d+)\.txt", path.name)
        if m:
            found.append((int(m[1]), path))
    return [p for _, p in sorted(found)]


def number(work, key):
    """最新の稿の番号。まだ無ければ 0。"""
    past = drafts(work, key)
    return int(past[-1].name.rsplit(".r", 1)[1][:-4]) if past else 0


def latest(work, key):
    """その場面の、いまの本文。確定稿、無ければ最新の稿。どちらも無ければ None。"""
    path = work.root / "accepted" / f"{key}.txt"
    past = [path] if path.is_file() else drafts(work, key)[-1:]
    return read_text(past[0]) if past else None


@alone
def put(work, key, body):
    """新しい稿を、上書きせずに足す。"""
    work.card(key)
    require(body.strip(), "稿が空")
    path = work.root / "drafts" / f"{key}.r{number(work, key) + 1}.txt"
    write_text(path, body.rstrip("\n") + "\n")
    return path


@alone
def accept(work, key, file=None, by=None, force=None):
    """稿を確定し、カードの変化を出来事に加える。誤りが残っていれば確定しない。"""
    from ..check import standing
    from ..check.rating import LOCKED
    work.journal.require_intact()
    card = work.card(key)
    past = drafts(work, key)
    require(file or past, f"{key} の稿が無い（drafts/{key}.r1.txt）")
    source = read_text(past[-1]) if past else None
    body = read_text(file) if file else source
    by = by or ("ai" if not file else "both" if past else "human")
    result = standing(work, card, body)
    locked = [e for e in result["errors"] if e["rule"] in LOCKED]
    require(not locked, "年齢の関門は、理由を書いても外せない：" + "、".join(e["detail"] for e in locked))
    if result["errors"] and not force:
        return dict(accepted=False, scene=key, errors=result["errors"], claims=result["claims"],
                    hint="直してもう一度確かめる。意図した例外なら --force に理由を書く")
    body = body.rstrip("\n") + "\n"
    require(by in rights.BY, "by は ai・human・both")
    target = work.root / "accepted" / f"{key}.txt"
    delta = changes(card)
    try:
        with rollback_files(work.root, [target], [work.journal.path, rights.path(work)]):
            write_text(target, body)
            row = work.journal.add("accept", key, at=card["at"], time=card.get("time"), branch=card.get("branch", work.branch),
                                   changes=delta, draft=dict(file=f"accepted/{key}.txt", sha256=digest(body), chars=result["chars"]),
                                   title=card.get("title"), why=force, by=by,
                                   check=dict(errors=len(result["errors"]), claims=result["claims"]))
            right = rights.record(work, key, body, by, source if by != "ai" else None)
    except BaseException:
        work.journal = Journal(work.journal.path)
        raise
    return dict(accepted=True, scene=key, n=row["n"], changes=len(delta), ai_share=right["ai_share"],
                claims=result["claims"], forced=bool(force))


@alone
def adopt(work, path, replace=False):
    """提案を正本へ移す。読めなくなる変更は、元へ戻して断る。"""
    work.journal.require_intact()
    path = Path(path)
    doc = load(path)
    require(isinstance(doc, dict), f"{path}：オブジェクトが要る")
    note = doc.pop("note", None)
    extra = doc.keys() - set(KINDS)
    require(not extra, f"{path}：知らない項目 {'、'.join(sorted(extra))}")
    require(any(doc.values()), f"{path}：中身が無い")
    after, ids, clash = {}, {}, []

    def target(kind, key=None):
        name = work.origin.get((kind, key), f"canon/{kind}.json") if key else f"canon/{kind}.json"
        file = work.root / name
        if name not in after:
            after[name] = load(file) if file.is_file() else {}
        return after[name]

    for kind, value in doc.items():
        if isinstance(value, dict):
            for key, row in value.items():
                known = (kind, key) in work.origin
                if known and not replace:
                    clash.append(f"{kind}.{key}")
                target(kind, key if known else None).setdefault(kind, {})[key] = row
                ids.setdefault(kind, []).append(key)
        else:
            require(isinstance(value, list), f"{path}：{kind} は配列")
            for row in value:
                key = row.get("id") if isinstance(row, dict) else None
                home = target(kind, key if (kind, key) in work.origin else None).setdefault(kind, [])
                at = next((i for i, r in enumerate(home) if key and r.get("id") == key), None)
                if at is None:
                    home.append(row)
                else:
                    if not replace:
                        clash.append(f"{kind}.{key}")
                    home[at] = row
                ids.setdefault(kind, []).append(key or row.get("w", "?"))
    require(not clash, f"すでに正本にある：{'、'.join(clash)}。置き換えるなら --replace")
    held = work.root / "plan" / "proposals" / "held" / path.name
    planned = work.root / "plan" / path.name
    move_held = held.is_file() and not planned.exists()
    done = work.root / "plan" / "proposals" / "done"
    goal = None
    if path.resolve().is_relative_to((work.root / "plan" / "proposals").resolve()):
        goal, n = done / path.name, 2
        while goal.exists():
            goal, n = done / f"{path.stem}-{n}{path.suffix}", n + 1
    targets = [work.root / name for name in after]
    if move_held:
        targets.extend([held, planned])
    if goal is not None:
        targets.extend([path, goal])
    try:
        with rollback_files(work.root, targets, [work.journal.path]):
            for name, value in after.items():
                save(work.root / name, value)
            if move_held:
                swap(held, planned)
            fresh = Work(work.root)
            fresh.cards  # noqa: B018
            fresh.journal.add("adopt", re.sub(r"[^A-Za-z0-9_.-]", "-", path.stem)[:64] or "proposal", ids=ids,
                              canon=fresh.canon_digest(), note=note)
            if goal is not None:
                done.mkdir(parents=True, exist_ok=True)
                swap(path, goal)
    except ZenithError as error:
        raise ZenithError(f"採用に失敗したため、元へ戻した：{error}") from None
    work.journal = fresh.journal
    return dict(adopted=ids, files=sorted(after), canon=fresh.canon_digest())


@alone
def seal(work, note="手で直した正本を承認"):
    """作者が正本を直接直した時、その状態を承認済みとして残す。"""
    with rollback_files(work.root, [], [work.journal.path]):
        work.journal.add("adopt", "by-hand", canon=work.canon_digest(), note=note)
    return dict(canon=work.canon_digest())


def drifted(work):
    """承認の後で、正本が手続きを通らずに変わっていないか。"""
    marks = [r["canon"] for r in work.journal.rows if r["op"] == "adopt" and r.get("canon")]
    return bool(marks) and marks[-1] != work.canon_digest()


@alone
def revoke(work, key, why):
    require(any(r["id"] == key and r["op"] == "accept" for r in work.journal.live(work.lineage())),
            f"{key} は現在の分岐で確定していない")
    with rollback_files(work.root, [], [work.journal.path]):
        row = work.journal.add("revoke", key, branch=work.branch, why=why)
    return dict(revoked=key, n=row["n"], note="本文は accepted/ に残る。出来事としては数えない")


@alone
def retcon(work, key, at, delta, why, time=None):
    """場面を伴わない訂正。後付けの設定変更を、理由と一緒に残す。"""
    with rollback_files(work.root, [], [work.journal.path]):
        row = work.journal.add("retcon", key, at=list(place(at)), time=time, branch=work.branch, changes=delta, why=why)
    return dict(retcon=key, n=row["n"])


def tampered(work):
    """確定稿が、確定した時の中身から変わっていないか。"""
    out = []
    for r in work.journal.live(work.lineage()):
        if r["op"] == "accept" and r.get("draft"):
            path = work.root / r["draft"]["file"]
            if not path.is_file() or digest(read_text(path)) != r["draft"]["sha256"]:
                out.append(r["id"])
    return out


__all__ = ["accept", "adopt", "drafts", "drifted", "latest", "put", "retcon", "revoke", "rows", "seal", "tampered"]
