"""作品が、いまどの工程にあるか。保存せず、ファイルから毎回読み取る。会話が切れても続きから入れる。"""
import re

from ..base import load, read_text, require, save
from ..check import alibi, arc, claims, inspect
from ..check.gap import planned
from ..check.patch import replace
from ..store.commit import drafts, drifted, put, tampered
from ..store.rights import missing
from ..store.threads import audit
from ..store.timeline import tag
from ..store.view import View
from . import talk, tickets

ROUNDS = 3


def accepted(work, branch=None):
    return {r["id"]: r for r in work.journal.live(work.lineage(branch)) if r["op"] == "accept"}


def proposals(work):
    folder = work.root / "plan" / "proposals"
    return sorted(folder.glob("*.json")) if folder.is_dir() else []


def load_or(path):
    return load(path) if path.is_file() else {}


def rounds(work, key):
    """その場面を何回直したか。同じ所を回り続けないための歯止め。"""
    return max(0, len(drafts(work, key)) - 1)


def examine(work, card, body):
    """機械検査と、確認票の結果。確認票は、いまの稿に対するものだけを使う。"""
    machine = inspect(work, card, body)
    sheet = claims.latest(work, card, body)
    errors = [f for f in machine["findings"] if f["severity"] == "error"]
    errors += [f for f in sheet["findings"] if f["severity"] == "error" and f["rule"] != "unanswered"]
    return dict(machine=machine, claims=sheet["status"], unseen=machine["unseen"], errors=errors, findings=machine["findings"] + sheet["findings"])


def scene_step(work, card):
    """1場面の次の一手。"""
    key = card["id"]
    view = View(work, card, planned(work, card["at"]))
    clash = [f for f in alibi.scene(work, card) if f["severity"] == "error"]
    if view.problems or view.conflicts or clash:
        why = [f"{p['at']}：{p['detail']}" for p in view.problems] + [f"{f['title']}：{f['detail']}" for f in clash] + [f"{c}：同じ格の事実が食い違う" for c in view.conflicts]
        return dict(scene=key, role="architect", why="カードと正本が食い違っている。" + "／".join(why), save=f"plan/{key}.json を直す")
    past = drafts(work, key)
    if not past:
        if talk.wanted(work, card) and not talk.ready(work, card):
            why = "会話の設計を作り直す" if talk.saved(work, card) else "会話の設計が、まだ無い"
            return dict(scene=key, role="talker", why=why, save=f"zenith talk {key} 設計の JSON")
        return dict(scene=key, role="writer", why="稿が無い", save=f"zenith put {key} 稿のファイル")
    body = read_text(past[-1])
    result = examine(work, card, body)
    if result["errors"]:
        if rounds(work, key) >= ROUNDS:
            return dict(scene=key, role="author", why=f"{ROUNDS}回直しても誤りが残った。カードか正本を見直すか、作者が直す", draft=past[-1].name,
                        errors=[f"{f['title']}：{f['detail'] or f['quote']}" for f in result["errors"]])
        return dict(scene=key, role="reviser", why="／".join(dict.fromkeys(f["title"] for f in result["errors"])), draft=past[-1].name,
                    save=f"zenith patch {key} 直しの JSON")
    if result["claims"] in ("none", "stale", "incomplete"):
        return dict(scene=key, role="verifier", why="確かめる役の照合が、この稿にまだ無い" if result["claims"] != "incomplete" else "確認票に、答えの無い項目がある",
                    draft=past[-1].name, save=f"zenith verify {key} 答えの JSON")
    if work.config.get("reader") and load_or(work.root / "reports" / f"{key}.reader.json").get("draft") != claims.mark(body):
        return dict(scene=key, role="reader", why="初めて読む人の感想を待っている", draft=past[-1].name, save=f"zenith read {key} 感想の JSON")
    fresh = [f["detail"] for f in result["findings"] if f["rule"] == "new_fact"]
    warns = [f"{f['title']}：{f['quote'] or f['detail']}" for f in result["findings"] if f["severity"] == "warn"]
    return dict(scene=key, role="author", why="確定を待っている", draft=past[-1].name, save=f"zenith accept {key}", 読み直す所=warns, 見ていないこと=result["unseen"], 正本に加える候補=fresh)


def step(work):
    waiting = [c for c in work.cards.values() if c["id"] not in accepted(work)]
    if proposals(work):
        names = [p.name for p in proposals(work)]
        return dict(role="author", why="正本への提案が、採否を待っている：" + "・".join(names), save=f"zenith adopt plan/proposals/{names[0]}")
    if not work.people:
        return dict(role="architect", task="people", why="人物も事実も、まだ無い", save="plan/proposals/first.json")
    if not waiting:
        return dict(role="architect", task="card", why="書く場面のカードが無い", save="plan/<場面ID>.json")
    return scene_step(work, waiting[0])


def moves(work, ahead=0):
    """手を付けられる仕事を、前から順に。ahead は、確定を待たずに先へ進む場面の数。"""
    first = step(work)
    if "scene" not in first or not ahead:
        return [first]
    waiting = [c for c in work.cards.values() if c["id"] not in accepted(work)][:ahead + 1]
    return [scene_step(work, c) for c in waiting]


def ticket(work, move):
    """次の役に渡す作業票。作者の番なら空。"""
    role = move["role"]
    if role == "author":
        return None
    if role == "architect":
        return tickets.architect(work, move.get("task", "card"))
    return make(work, role, move["scene"])


def make(work, role, key):
    card = work.card(key)
    require(role in ("talker", "writer", "reviser", "verifier", "reader"), "場面の作業票は talker・writer・reviser・verifier・reader")
    if role in ("talker", "writer"):
        return (tickets.talker if role == "talker" else tickets.writer)(work, card)
    past = drafts(work, key)
    require(past, f"{key} の稿が無い")
    body = read_text(past[-1])
    if role == "reviser":
        result = examine(work, card, body)
        todo = result["errors"] or [f for f in result["findings"] if f["severity"] == "warn"]
        require(todo, f"{key} に、直す所は無い")
        return tickets.reviser(work, card, body, todo)
    return tickets.verifier(work, card, body) if role == "verifier" else tickets.reader(work, card, body)


def patch(work, key, doc, allow=()):
    """直しを1段落ずつ当てる。悪くなった直しは捨て、残りだけで新しい稿を作る。"""
    card, past = work.card(key), drafts(work, key)
    require(past, f"{key} の稿が無い")
    require(isinstance(doc, dict) and isinstance(doc.get("patches"), list) and doc["patches"], "直しは {\"patches\": [{\"line\": 行番号, \"text\": \"段落\"}]} の形")
    body, done, refused = read_text(past[-1]), [], []
    before = inspect(work, card, body)["counts"]
    # 下から当てれば、段落の中の改行が増えても、上の行番号は動かない。
    for row in sorted(doc["patches"], key=lambda r: -r["line"]):
        result = replace(work, card, body, row["line"], row["text"], allow)
        body = result.pop("body")
        (done if result["patched"] else refused).append(result)
    saved = put(work, key, body).name if done else None
    return dict(scene=key, draft=saved, patched=done, refused=refused, before=before, left=inspect(work, card, body)["counts"])


def grown(work, key):
    """本文で新しく決まった事実のうち、まだ正本に無いもの。番号は 1 から。"""
    card = work.card(key)
    row = accepted(work).get(key)
    past = drafts(work, key)
    require(row or past, f"{key} の稿が無い")
    body = read_text(work.root / row["draft"]["file"] if row else past[-1])
    return [dict(n=n, text=f["detail"], quote=f["quote"]) for n, f in enumerate((f for f in claims.latest(work, card, body)["findings"] if f["rule"] == "new_fact"), 1)]


def keep(work, key, picks):
    """選んだ事実を、正本への提案にする。知っているのは、その場にいた人だけとして書く。"""
    card, rows = work.card(key), {r["n"]: r for r in grown(work, key)}
    require(picks and all(n in rows for n in picks), f"番号は {'・'.join(map(str, rows)) or 'なし'} から選ぶ")
    taken = [int(m[1]) for k in work.facts for m in [re.fullmatch(re.escape(key) + r"-(\d+)", k)] if m]
    first = max(taken, default=0) + 1
    facts = [{"id": f"{key}-{first + i}", "text": rows[n]["text"], "known": card["cast"], "from": card["at"], "note": f"{key}「{rows[n]['quote']}」"} for i, n in enumerate(picks)]
    path = work.root / "plan" / "proposals" / f"{key}-new.json"
    save(path, {"facts": facts})
    return dict(proposal=str(path), facts=facts, next=f"文と known を見て直し、`zenith adopt {path}`")


def impressions(work, key, doc):
    """初読の感想を残す。予想が真相を言い当てていれば、伏せ方の失敗として知らせる。"""
    from ..check.secrets import Flat, traces
    card, past = work.card(key), drafts(work, key)
    require(past, f"{key} の稿が無い")
    body = read_text(past[-1])
    view, leaks = View(work, card, planned(work, card["at"])), []
    for guess in doc.get("guess", []):
        for secret in view.barred():
            if traces(Flat(str(guess)), work.facts[secret]["secret"]):
                leaks.append(f"{secret}：{guess}")
    save(work.root / "reports" / f"{key}.reader.json", dict(scene=key, draft=claims.mark(body), **{k: v for k, v in doc.items() if k not in ("scene", "draft")}))
    return dict(scene=key, 読者が言い当てた真相=leaks, 迷った所=[r.get("quote") for r in doc.get("lost", [])], 退屈した所=[r.get("quote") for r in doc.get("bored", [])], 続き=doc.get("next"))


def overview(work):
    done = accepted(work)
    ledger, alarms = audit(work), []
    if work.journal.broken:
        alarms.append(f"journal.jsonl の {work.journal.broken}行目が書き換えられている")
    if drifted(work):
        alarms.append("canon/ が、採用の手続きを通らずに変わっている。作者の変更なら `zenith adopt --seal`")
    alarms += [f"{k} の確定稿が、確定した時から変わっている" for k in tampered(work)]
    silent = [k for k, f in work.facts.items() if "secret" in f and re.search("[一-龠々]", "".join(f["secret"].get("words", []))) and not f["secret"].get("read")]
    if silent:
        alarms.append(f"伏せる語に読み（read）が無く、かな書きの漏れを見つけられない：{'・'.join(silent[:8])}")
    if work.config.get("commercial"):
        lacking = [r["name"] for r in missing(work)]
        if lacking:
            alarms.append(f"商用の作品で、許諾の記録が無い素材がある：{'・'.join(lacking[:8])}（`zenith rights`）")
    out = dict(作品=work.config["title"], 分岐=work.branch, 人物=len(work.people), 事実=len(work.facts), 確定=f"{len(done)}/{len(work.cards)}場面",
               字数=sum(r["draft"]["chars"] for r in done.values()))
    if alarms:
        out["警告"] = alarms
    if ledger["findings"]:
        out["伏線"] = [f"{f['thread']}（{tag(f['at'])}）：{f['fix']}" for f in ledger["findings"][:8]]
    shape = arc.brief(work)[1]
    if shape:
        out["構成"] = shape[:8]
    move = step(work)
    out["次"] = dict(役=move["role"] if move["role"] == "author" else tickets.ROLES[move["role"]], **{k: v for k, v in move.items() if k not in ("role", "task")})
    return out


def answers(path):
    """AI の返事から JSON を取り出す。前後の飾りは許すが、中身は直さない。"""
    from .extract import document
    return document(read_text(path)) if not str(path).endswith(".json") else load(path)
