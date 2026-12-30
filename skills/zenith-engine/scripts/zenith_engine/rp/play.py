"""手元のモデルだけで遊ぶ、文字の画面。会話は、この機械から外へ出ない。"""
from ..base import ZenithError, require
from ..connect.models import VIA
from .turn import again, ask, build, keep, show

HELP = "空行で送る。/戻る 1回巻き戻す　/状態 いまの状態　/再開 止めた物語を続ける　/終わる"


def route(work):
    """作品の年齢の区分に合った、モデルの設定。zenith.json の models に、rp と rp.adult のように書く。"""
    models = work.config.get("models", {})
    return {**models.get("rp", {}), **models.get("rp." + work.config.get("rating", "all"), {})}


def reply(session, user, call, tries=2):
    """返事を1つもらい、検査に通るまで、もう1度だけ書き直させる。"""
    ticket, errors = build(session, user), []
    for _ in range(tries):
        raw = call(ticket)
        done = keep(session, raw, user=user)
        if done["kept"]:
            return session.turns()[-1]["reply"], done
        errors, ticket = done["errors"], again(session, raw, user)
    raise ZenithError("返事が検査に通らなかった（" + "、".join(dict.fromkeys(f["title"] for f in errors)) + "）。この番は記録していない。言い方を変えて、もう一度送る")


def play(session, via="local", say=print, read=input, **options):
    require(via in ("local", "command"), "この画面は、手元のモデル（--via local か --via command）だけで動く")
    say(HELP)
    if session.turns():
        say("\n" + session.turns()[-1]["reply"] + "\n")
    elif session.doc.get("scene"):
        say("\n" + session.doc["scene"] + "\n")
    while True:
        rows = []
        try:
            while (line := read("> " if not rows else "… ")).strip() and not line.startswith("/"):
                rows.append(line)
        except EOFError:
            return dict(回=len(session.turns()))
        order = line.strip()
        try:
            if order == "/終わる":
                return dict(回=len(session.turns()))
            if order == "/戻る":
                session.undo()
                say("（1回戻した）")
            elif order == "/再開":
                session.add("go")
            elif order == "/状態":
                say("\n".join(f"{k}：{v}" for k, v in show(session).items()))
            elif order.startswith("/"):
                say(HELP)
            if rows:
                user = "\n".join(rows)
                got = ask(session, user)
                if "止まった" in got:
                    say(got["止まった"])
                    continue
                body, done = reply(session, user, lambda t: VIA[via](t, **options)["text"])
                say("\n" + body + "\n")
        except ZenithError as error:
            say(f"（{error}）")
