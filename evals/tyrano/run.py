"""書き出した .ks を、本物の TyranoScript で全部の道まで遊び、元の台本と突き合わせる。画面の文と選択肢、変数の値を比べる。

    git clone https://github.com/ShikemokuMK/tyranoscript 置き場所     （再配布が禁じられているので、同梱しない）
    python3 evals/tyrano/run.py --engine 置き場所

要る物は Node と Playwright の Chromium。画面に出た名前・文・選択肢を、そのまま読み取って比べる。
"""
import argparse
import base64
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from threading import Thread
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "skills/zenith-engine/scripts")]

from tests.test_script import SHOP, rand  # noqa: E402
from zenith_engine.script import out  # noqa: E402
from zenith_engine.script.flow import Player, transcripts  # noqa: E402
from zenith_engine.script.read import read  # noqa: E402
from zenith_engine.script.run import gather, one  # noqa: E402
from zenith_engine.script.zs import parse, stamp, voiced, write  # noqa: E402
from zenith_engine.store.work import Work  # noqa: E402

# 記法で書ける物を、まとめて置いた台本。
MARKS = r"""# 字の試し
~ n = 0
~ a = false

== top.1 ｜ 廊下 ｜ 夜
ハル「｜時計台《とけいだい》の、四分《よんぷん》前。」
\;セミコロンで始まる。
\#印で始まる。
\*星で始まる。
\@印で始まる。
\_下線で始まる。
ハル「[角]と\\円と%割合と&記号と<b>札</b>と"引用"と'一重'」
（灯が\n消える。）
ハル「一行目\n二行目」
? [角] "引用" '一重' `逆` \\円 <b>太い</b> & と -> two
? &から始まる -> two
? %から始まる {n < 1} +a -> two
? 見えない {n > 5} -> two
? 残る

残った先。
{!a, (n == 0 | n > 3)}
    ハル「まだ」
    ? 中の選択 -> two
    ? 続ける
        ~ n += 2
        ハル「続けた」
    合流した。
{n >= 2} -> two
{else} -> top.1

== two
~ n += 1
{n > 4} -> END 数えた
? 戻る -> top.1
? 終える
    => END 終えた
"""


DOT = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==")


def handler(engine, files):
    class Serve(SimpleHTTPRequestHandler):
        def do_GET(self):
            path = self.path.split("?")[0]
            body = files.get(path)
            if body is None and path.startswith("/data/scenario/"):
                body = b"[s]\n"  # 渡されていない台本は、着いた所で止まる
            if body is None and path.endswith((".png", ".jpg")) and not Path(self.translate_path(path)).is_file():
                body = DOT
            if body is None:
                return super().do_GET()
            self.send_response(200)
            self.send_header("Content-Type", "image/png" if body is DOT else "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            return self.wfile.write(body)

        def log_message(self, *a):
            pass
    return partial(Serve, directory=str(engine))


def real(engine, sheets, limit=80, depth=8, shots=None):
    """{名: .ks の全文} を本物で遊ぶ。→ ({名: {道: [[(名前, 文)], [選択肢]]}}, 困ったこと)"""
    engine = Path(engine)
    config = (engine / "data/system/Config.tjs").read_text(encoding="utf-8")
    for key, value in (("chSpeed", "1"), ("skipSpeed", "0"), ("debugMenu.visible", "true"), ("autoRecordLabel", "false")):
        config, n = re.subn(rf"^;{re.escape(key)}\s*=.*$", f";{key} = {value};", config, flags=re.M)
        config += "" if n else f"\n;{key} = {value};\n"
    files = {f"/data/scenario/{k}.ks": v.encode() for k, v in sheets.items()}
    files.update({"/data/scenario/first.ks": b"[s]\n", "/data/system/Config.tjs": config.encode()})
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler(engine, files))
    Thread(target=server.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory() as d:
        job, done = Path(d) / "job.json", Path(d) / "done.json"
        job.write_text(json.dumps(dict(base=f"http://127.0.0.1:{server.server_port}", names=list(sheets), limit=limit, depth=depth, shots=shots)), encoding="utf-8")
        subprocess.run(["node", str(Path(__file__).with_name("drive.js")), str(job), str(done)], check=True, timeout=900)
        server.shutdown()
        got = json.loads(done.read_text(encoding="utf-8"))
    return got["paths"], got["trouble"]


def bare(value):
    return re.sub(r"《[^》]*》|｜", "", value)


def told(script, limit=80, depth=8):
    """台本そのものが、道ごとに見せるはずの物。[[(名前, 文)], [選択肢], 変数]"""
    out = {}
    for path, (shown, ways) in transcripts(script, limit, depth).items():
        p = Player(script)
        p.go()
        for n in path:
            p.choose(n)
            p.go()
        out[",".join(map(str, path))] = [[[who, bare(t)] for who, t in shown], [bare(w) for w in ways], p.env]
    return out


def near(path):
    """手書きの物を比べる形。1枚の中の区切り、改行、台詞の外側のかぎ括弧、変数の名の違いは見ない。"""
    out = []
    for who, said in [voiced(*x) for x in path[0]] if path else ():
        said = re.sub(r"[「」\s]", "", said)
        out[-1:] = [[who, out[-1][1] + said]] if out and out[-1][0] == who else [*out[-1:], [who, said]]
    return path and [out, path[1]]


def cases(seeds):
    yield "marks", parse(stamp(MARKS)[0])
    yield "shop", parse(stamp(SHOP)[0])
    work = Work(ROOT / "examples/four-minutes")
    yield "four", one(work, gather(work, []))
    for n in range(seeds):
        yield f"r{n}", parse(stamp(write(rand(n)))[0])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--engine", required=True, help="TyranoScript を置いたフォルダ")
    ap.add_argument("--seeds", type=int, default=40, help="乱数で作る台本の数")
    ap.add_argument("--shots", help="画面の写しを置くフォルダ")
    ap.add_argument("--read", nargs="*", default=[], help="手書きの .ks。読み取った台本と、本物の動きを比べる")
    ap.add_argument("--save", help="本物の記録を足す JSON")
    a = ap.parse_args()
    begin = time.time()
    scripts = {} if a.read else dict(cases(a.seeds))
    sheets = {k: out.tyrano(v) for k, v in scripts.items()}
    for f in map(Path, a.read):
        sheets[f.stem] = f.read_text(encoding="utf-8")
        body, left = read(sheets[f.stem], ".ks", f.stem)
        scripts[f.stem] = parse(body)
        print(f"{f.name}：読めない行 {len(left)}", *left, sep="\n  ")
    got, trouble = real(a.engine, sheets, shots=a.shots)
    paths = wrong = 0
    for name, script in scripts.items():
        want = told(script)
        paths += len(want)
        for k in sorted(set(want) | set(got[name])):
            mine, its = want.get(k), got[name].get(k)
            if a.read:
                mine, its = near(mine), near(its)
            if mine != its:
                wrong += 1
                if wrong <= 8:
                    print(f"× {name} [{k}]\n  台本 {json.dumps(mine, ensure_ascii=False)}\n  実機 {json.dumps(its, ensure_ascii=False)}")
    if a.save:
        file = Path(a.save)
        old = json.loads(file.read_text(encoding="utf-8")) if file.exists() else {}
        file.write_text(json.dumps({**old, **{f"{k}.ks": {path: x[:2] for path, x in v.items()} for k, v in got.items()}}, ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
    print(json.dumps(dict(scripts=len(scripts), paths=paths, wrong=wrong, trouble=trouble[:8], seconds=round(time.time() - begin, 1)), ensure_ascii=False))
    return 1 if wrong or trouble else 0


if __name__ == "__main__":
    sys.exit(main())
