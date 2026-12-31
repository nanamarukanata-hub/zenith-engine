"""モデルを呼ぶ。Claude Code の `claude -p`、ローカルの OpenAI 互換サーバー、任意のコマンドの3通り。

資料にひそむ命令が作者のファイルや道具に触れないよう、どの呼び方でも、道具・接続・利用者の設定を渡さない。
"""
from http.client import HTTPException
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from ..base import ZenithError, require


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def pipe(name, args, prompt, timeout, **where):
    """子のコマンドへ渡し、(終わり方, 返事, 誤りの文) を受け取る。起動できない時、答えない時、字が読めない時も、わけを言う。"""
    try:
        run = subprocess.run(args, input=prompt.encode("utf-8"), capture_output=True, timeout=timeout, **where)
    except subprocess.TimeoutExpired:
        raise ZenithError(f"{name}が、{timeout}秒待っても答えない") from None
    except OSError as error:
        raise ZenithError(f"{name}を起動できない：{error.strerror or error}") from None
    said = run.stderr.decode("utf-8", "replace")
    try:
        return run.returncode, run.stdout.decode("utf-8").replace("\r\n", "\n"), said
    except UnicodeDecodeError:
        raise ZenithError(f"{name}の返事が UTF-8 ではない") from None


def claude(prompt, model=None, effort=None, timeout=900):
    exe = shutil.which("claude")
    require(exe, "claude コマンドが無い。--via local か --via command を使う")
    args = [exe, "-p", "--strict-mcp-config", "--setting-sources", "", "--tools", "", "--no-session-persistence", "--output-format", "json"]
    args += ["--model", model] if model else []
    args += ["--effort", effort] if effort else []
    with tempfile.TemporaryDirectory(prefix="zenith-") as empty:
        _, out, said = pipe("claude", args, prompt, timeout, cwd=empty)
    try:
        doc = json.loads(out)
    except json.JSONDecodeError:
        raise ZenithError(f"claude が答えを返さなかった：{(said or out)[-300:]}") from None
    require(not doc.get("is_error"), f"claude：{str(doc.get('result'))[-300:]}")
    usage = doc.get("usage", {})
    return dict(text=doc["result"], cost=doc.get("total_cost_usd", 0), out=usage.get("output_tokens"))


def local(prompt, model=None, url="http://127.0.0.1:8080/v1", timeout=900, **_):
    """手元のサーバーだけにつなぐ。外の宛先と、よそへの転送は断る。"""
    host = urlsplit(url)
    require(host.scheme == "http" and host.hostname in ("127.0.0.1", "localhost", "::1"), "--url は、この機械の http://127.0.0.1 だけ")
    body = json.dumps({"model": model or "local", "messages": [{"role": "user", "content": prompt}], "temperature": 0.8}).encode()
    request = Request(url.rstrip("/") + "/chat/completions", data=body, headers={"Content-Type": "application/json"})
    try:
        with build_opener(ProxyHandler({}), NoRedirect()).open(request, timeout=timeout) as answer:
            doc = json.loads(answer.read(32 * 1024 * 1024))
    except (OSError, HTTPException) as error:
        raise ZenithError(f"ローカルのモデルにつながらない：{error}") from None
    except ValueError:
        raise ZenithError("ローカルのモデルの返事が、読める形ではない") from None
    try:
        return dict(text=doc["choices"][0]["message"]["content"], cost=0, out=doc.get("usage", {}).get("completion_tokens"))
    except (KeyError, IndexError, TypeError):
        raise ZenithError("ローカルのモデルの返事が、読める形ではない") from None


def command(prompt, line=None, timeout=900, **_):
    """任意のコマンドの標準入力へ渡し、標準出力を受け取る。"""
    require(line, "--via command には --command が要る")
    # Windows では、1行のまま渡す。引用符と逆斜線の読み方を、その OS に任せる。
    code, out, said = pipe("コマンド", line if os.name == "nt" else shlex.split(line), prompt, timeout)
    require(code == 0, f"コマンドが失敗した：{said[-300:]}")
    return dict(text=out, cost=0, out=None)


VIA = {"claude": claude, "local": local, "command": command}
__all__ = ["Path", "VIA"]
