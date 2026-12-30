"""主張の照合。確かめる役のAIには採点をさせず、本文に何が書いてあるかを引用つきで答えさせる。

引用が本文に実在するか、順が合うか、知っていてよい人か、正本と合うかは、ここで計算して決める。
"""
from collections import Counter

from ..base import digest, load, norm, require, save, shape
from ..lang.kana import numbers
from ..lang.lexicon import Lexicon
from ..lore.book import FIRM, of as lore_of
from ..recall.index import Index, of_work, terms
from ..store.card import deed
from ..store.view import View
from .rules import make
from .secrets import Flat, plain

BEAT = ("done", "tried", "denied", "absent")
SECRET = ("stated", "guessable", "absent")
MATCH = ("agree", "conflict", "absent")


def mark(body):
    """稿の目印。字下げや改行だけを直しても、照合は取り直さなくてよい。"""
    return digest("".join(body.split()))[:16]


def sheet(work, card, body, view=None):
    """この稿に対する質問票。項目は、カードと正本から機械的に作る。"""
    view = view or View(work, card)
    items = []

    def ask(key, text, choices=None, **more):
        items.append(dict(id=key, ask=text, **({"answer": " / ".join(choices)} if choices else {}), **more))

    for b in card["beats"]:
        ask(f"beat:{b['id']}", f"{work.name(b['who'])}：{deed(b)}　この行動は、本文で実際に行われたか", BEAT)
    for key in view.barred():
        ask(f"secret:{key}", f"真相「{work.facts[key]['text']}」が、本文だけを読んだ人に伝わるか。別の言葉で書いてあれば stated、書いてはいないが言い当てられるなら guessable", SECRET)
    for key in view.active:
        f = work.facts[key]
        unaware = [w for w in view.cast if not view.aware(w, key)]
        if unaware and f.get("known", ["*"]) != ["*"] and key not in view.barred():
            ask(f"aware:{key}", f"「{f['text']}」を、{'・'.join(work.name(w) for w in unaware)}はまだ知らない。知っている前提で話すか動く所があるか", ("yes", "no"))
    for key, r in view.misled.items():
        if key not in view.active:
            continue
        if r["kind"] == "lie" and r["by"] in view.cast:
            ask(f"lie:{key}", f"{work.name(r['by'])}が「{r['as']}」と言うか、そう思わせる台詞があるか", ("done", "absent"))
        if r["kind"] == "trick" or view.pov not in r["to"]:
            ask(f"fair:{key}", f"「{r['as']}」と、台詞ではなく地の文が、事実として言い切っている所があるか", ("yes", "no"))
    chosen = list(dict.fromkeys([*card.get("use", []), *(n for b in card["beats"] for n in b.get("needs", []))]))
    open_facts = {k for k in view.active if view.secrets.get(k) not in ("hidden", "held", "reader_only")}
    # 本文と関わりの深い事実を、カードに無くても3つまで足す。
    chosen += [k for k, _ in of_work(work, open_facts - set(chosen)).search(body, 3)]
    for key in chosen:
        if key in open_facts:
            meant = [f"{work.name(w)}が「{said}」と言うか思うのは、作者の決めた嘘か思い込みなので数えない" for w in view.cast for said in [view.believes(w, key)] if said]
            ask(f"fact:{key}", f"正本「{work.facts[key]['text']}」に反する記述があるか" + (f"（{'。'.join(meant)}）" if meant else ""), MATCH)
    for who in view.cast:
        p, state = work.people[who], {**work.people[who].get("look", {}), **view.state.of(who)}
        known = "、".join(f"{k}は{v}" for k, v in state.items() if v not in (None, False) and k != "place")
        if known:
            ask(f"state:{who}", f"{work.name(who)}：{known}。これに反する記述があるか", MATCH)
        voice = "、".join(x for x in (p.get("voice", ""), "一人称は" + "・".join(p["self"]) if p.get("self") else "",
                                      *(f"{work.name(t)}を「{w}」と呼ぶ" for t, w in p.get("calls", {}).items() if t in view.cast)) if x)
        if voice:
            ask(f"voice:{who}", f"{work.name(who)}の話し方：{voice}。これに反する台詞があるか", MATCH)
    for key, question, choices in source(work, view, body):
        ask(key, question, choices)
    for key, before in view.stock_before.items():
        if work.stock[key]["name"] in body or any(key in b.get("spend", {}) or key in b.get("gain", {}) for b in card["beats"]):
            ask(f"stock:{key}", f"{work.stock[key]['name']}は、場面の始めに {before} ある。本文を読むと、終わりにいくつ残るか。value に数で答える", value="数か null")
    ask("time", f"場面の時刻は {card.get('time') or '指定なし'}、場所は {card.get('place') or '指定なし'}。これに反する記述があるか", MATCH)
    ask("pov", f"視点は{work.name(card['pov'])}。ほかの人物の内心を、地の文が事実として断定している所を全部挙げる", items="[{\"quote\": \"…\"}]")
    ask("after", f"終点は「{card['stop']}」。その後に、別の出来事が続いているか", ("yes", "no"))
    ask("new", "上の正本とカードに無い、後の話を縛る新しい事実（家族、過去、地名、組織、能力、約束、名前）を全部挙げる。描写のための小物は挙げない",
        items="[{\"text\": \"…\", \"quote\": \"…\"}]")
    ask("typo", "誤字、脱字、余分な字、変換の誤り、助詞の抜けや重なりを、頭から1文ずつ見て全部挙げる。text に直した形を書く。訛り、口癖、わざと言いさした台詞は挙げない",
        items="[{\"text\": \"…\", \"quote\": \"…\"}]")
    return dict(scene=card["id"], draft=mark(body), items=items)


def source(work, view, body, near=5):
    """原作資料からの問い。言い換えて書かれた分は、機械では拾いきれないので、確かめる役に見てもらう。"""
    lore = lore_of(work)
    if lore is None:
        return
    lexicon = Lexicon(work.words)

    def close(rows):
        """本文と関わりの深いものだけに絞る。"""
        rows = {r.id: r for r in rows}
        return [rows[k].text for k, _ in Index({k: r.text for k, r in rows.items()}, lexicon).search(body, near)] if rows else []

    events = [r for r in lore.get("event", None) if not r.words]
    ahead = close(r for r in events if lore.phase(r) == "later")
    if ahead:
        yield "lore-early", "原作のこの時点では、次のことはまだ起きていない。起きたこと、決まっていることとして書いた所があるか：" + "／".join(ahead), ("yes", "no")
    for who in view.cast:
        blind = close(r for r in events if r.grade in FIRM and lore.phase(r) == "now" and not lore.aware(r, who))
        if blind:
            yield f"lore-unaware:{who}", f"{work.name(who)}は、次のことを知らない。知っている前提で話すか動く所、{work.name(who)}の視点の地の文が明かしている所があるか：" + "／".join(blind), ("yes", "no")
    unsure = close(r for r in events if r.grade in ("guess", "dropped"))
    if unsure:
        yield "lore-unsure", "次のことは、確かめられていない推測か、採用されなかった設定。事実として書いた所があるか：" + "／".join(unsure), ("yes", "no")
    for who in view.cast:
        limits = [f"{r.say}は、{r.limit}" for r in lore.get("power", who=who) if r.limit and r.grade in FIRM and r.say in body]
        rules = [r.text for r in lore.get("never", who=who) if r.grade in FIRM] + limits
        if rules:
            yield f"lore:{who}", f"原作の{work.name(who)}：{'／'.join(rules)}。これを破っている所があるか", MATCH


def told(work, card):
    """作者がすでに書いている文の索引。事実のほか、人物・伏線・カードの文も含む。"""
    docs = {f"fact:{k}": f["text"] for k, f in work.facts.items()}
    docs.update({f"cover:{k}": f["secret"]["cover"] for k, f in work.facts.items() if f.get("secret", {}).get("cover")})
    docs.update({f"thread:{k}": t["text"] for k, t in work.threads.items()})
    for who, p in work.people.items():
        look = "、".join(f"{k}は{v}" for k, v in p.get("look", {}).items())
        docs[f"who:{who}"] = " ".join([p["name"], *p.get("aka", []), p.get("role", ""), p.get("voice", ""), p.get("want", ""), p.get("limit", ""), p.get("belief", ""), look])
    docs["card"] = " ".join([card["goal"], card.get("turn", ""), card["stop"], card.get("place", ""), *(b["do"] for b in card["beats"]), *(t.get("as", "") for t in card.get("threads", []))])
    return Index(docs, Lexicon(work.words)), docs


class Judge:
    def __init__(self, work, card, body):
        self.work, self.card, self.body, self.view = work, card, body, View(work, card)
        self.flat, self.found = Flat(body), []

    def spot(self, quote):
        """引用の位置。3字未満や、本文に無い引用は認めない。"""
        q = plain(quote) if isinstance(quote, str) else ""
        at = self.flat.text.find(q) if len(q) >= 3 else -1
        return self.flat.at[at] if at >= 0 else None

    def add(self, rule, a, detail, severity=None, **more):
        at = self.spot(a.get("quote"))
        self.found.append(make(rule, at, (a.get("quote") or "")[:60], detail, severity, claim=True, **more))


def judge(work, card, body, answers):
    """答えを正本と突き合わせる。結果は、機械検査と同じ形の指摘。"""
    j = Judge(work, card, body)
    want = sheet(work, card, body, j.view)
    require(isinstance(answers, dict) and isinstance(answers.get("answers"), list), "確認票：answers の配列が要る")
    if answers.get("draft") not in (None, want["draft"]) or answers.get("scene") not in (None, want["scene"]):
        return dict(status="stale", findings=[], unanswered=[])
    given, unanswered = {}, []
    for a in answers["answers"]:
        shape(a, "id", "answer quote who value items note", "確認票")
        require(isinstance(a["id"], str) and a["id"] not in given, "確認票：IDが重複しているか、文字列でない")
        given[a["id"]] = a

    def miss(key, why):
        unanswered.append(key)
        j.found.append(make("unanswered", None, "", f"{key}：{why}", claim=True))

    index, docs = told(work, card)

    def known(text):
        keys = terms(text)
        near = [terms(docs[k]) for k, _ in index.search(text, 3)]
        return not keys or any(len(keys & t) >= 0.6 * len(keys) for t in near) or len(keys & sum(near, Counter())) >= 0.8 * len(keys)

    done = {}
    for item in want["items"]:
        key, a = item["id"], given.get(item["id"])
        kind, _, name = key.partition(":")
        if a is None:
            miss(key, "答えが無い")
            continue
        answer = a.get("answer")
        if "answer" in item and answer not in item["answer"].split(" / "):
            miss(key, f"{item['answer']} のどれかで答える")
            continue
        needs_quote = answer in ("done", "tried", "denied", "stated", "guessable", "conflict", "yes")
        at = j.spot(a.get("quote"))
        if needs_quote and at is None:
            miss(key, "引用が本文に無い")
            continue
        if kind == "beat":
            if answer == "done":
                done[name] = at
            else:
                j.add({"tried": "beat_tried", "denied": "beat_denied", "absent": "beat_missing"}[answer], a, name, beat=name)
        elif kind == "secret" and answer != "absent":
            mode = j.view.secrets[name]
            hard = answer == "stated" and mode != "reader_only"
            j.add("secret_meaning", a, f"{name}：{answer}", "error" if hard else "warn", fact=name)
        elif kind == "aware" and answer == "yes":
            j.add("speaker_unaware", a, name, fact=name)
        elif kind == "lie" and answer == "absent":
            j.add("lie_missing", a, f"{name}：「{j.view.misled[name]['as']}」")
        elif kind == "fair" and answer == "yes":
            j.add("narrator_lies", a, name)
        elif kind in ("fact", "state", "voice") and answer == "conflict":
            j.add({"fact": "fact_conflict", "state": "state_conflict", "voice": "voice_conflict"}[kind], a, f"{name}：{a.get('note', '')}")
        elif kind in ("lore-early", "lore-unaware", "lore-unsure") and answer == "yes" or kind == "lore" and answer == "conflict":
            j.add({"lore": "lore_never"}.get(kind, kind.replace("-", "_")), a, "：".join(x for x in (work.name(name) if name else "", a.get("note", "")) if x))
        elif kind == "stock":
            if "value" not in a:
                miss(key, "数か null が要る")
                continue
            value = a["value"]
            if isinstance(value, str):
                value = next((int(n) for n, *_ in numbers(value + "本")), None)
                if value is None:
                    miss(key, "数か null が要る")
                    continue
            if value is not None and type(value) is not int:
                miss(key, "整数か null が要る")
                continue
            if value is not None and value != j.view.stock_after[name]:
                j.add("stock_mismatch", a, f"{work.stock[name]['name']}：本文では {value}、カードでは {j.view.stock_after[name]}", "error")
        elif key == "time" and answer == "conflict":
            j.add("time_conflict", a, a.get("note", ""), "error")
        elif key == "after" and answer == "yes":
            j.add("past_stop", a, a.get("note", ""))
        elif key in ("pov", "new", "typo"):
            rows = a.get("items")
            if not isinstance(rows, list):
                miss(key, "items の配列が要る（指摘なしは空配列）")
                continue
            for row in rows:
                if not isinstance(row, dict) or j.spot(row.get("quote")) is None or key in ("new", "typo") and not isinstance(row.get("text"), str):
                    miss(key, "指摘の引用か内容が欠けている")
                    continue
                if key == "new" and known(row.get("text", "")):
                    continue
                j.add({"pov": "head_hop", "new": "new_fact", "typo": "typo"}[key], row, row.get("text", ""))
    for b in card["beats"]:
        late = [x for x in b.get("after", []) if x in done and b["id"] in done and done[b["id"]] < done[x]]
        if late:
            j.found.append(make("beat_order", done[b["id"]], given["beat:" + b["id"]]["quote"][:60], f"{b['id']} が、前提の {'・'.join(late)} より先", "warn", claim=True))
    status = "incomplete" if unanswered else "failed" if any(f["severity"] == "error" for f in j.found) else "ok"
    return dict(status=status, findings=j.found, unanswered=unanswered)


def path(work, key):
    return work.root / "reports" / f"{key}.claims.json"


def file(work, card, body, answers):
    """答えを保存し、突き合わせた結果を返す。"""
    result = judge(work, card, body, answers)
    require(result["status"] != "stale", "確認票が、別の稿に対する答えになっている")
    save(path(work, card["id"]), dict(scene=card["id"], draft=mark(body), answers=answers["answers"]))
    return result


def latest(work, card, body):
    """今の稿に対する確認が済んでいるか。商用の作品では、済むまで確定させない。"""
    target = path(work, card["id"])
    result = judge(work, card, body, load(target)) if target.is_file() else dict(status="none", findings=[])
    errors = [f for f in result["findings"] if f["severity"] == "error"]
    if result["status"] in ("none", "stale") and work.config.get("commercial"):
        errors.append(make("unanswered", None, "", "この稿は、確かめる役の照合をまだ受けていない（zenith verify）"))
    return dict(status=result["status"], errors=errors, findings=result["findings"])


__all__ = ["file", "judge", "latest", "mark", "norm", "path", "sheet"]
