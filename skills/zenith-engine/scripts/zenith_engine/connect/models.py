"""モデルを呼ぶ。Claude Code の `claude -p`、ローカルの OpenAI 互換サーバー、任意のコマンドの3通り。

資料にひそむ命令が作者のファイルや道具に触れないよう、どの呼び方でも、道具・接続・利用者の設定を渡さない。
"""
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


def claude(prompt, model=None, effort=None, timeout=900):
    exe = shutil.which("claude")
    require(exe, "claude コマンドが無い。--via local か --via command を使う")
    args = [exe, "-p", "--strict-mcp-config", "--setting-sources", "", "--tools", "", "--no-session-persistence", "--output-format", "json"]
    args += ["--model", model] if model else []
    args += ["--effort", effort] if effort else []
    with tempfile.TemporaryDirectory(prefix="zenith-") as empty:
        run = subprocess.run(args, input=prompt, cwd=empty, capture_output=True, encoding="utf-8", timeout=timeout)
    try:
        doc = json.loads(run.stdout)
    except json.JSONDecodeError:
        raise ZenithError(f"claude が答えを返さなかった：{(run.stderr or run.stdout)[-300:]}") from None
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
    except OSError as error:
        raise ZenithError(f"ローカルのモデルにつながらない：{error}") from None
    try:
        return dict(text=doc["choices"][0]["message"]["content"], cost=0, out=doc.get("usage", {}).get("completion_tokens"))
    except (KeyError, IndexError, TypeError):
        raise ZenithError("ローカルのモデルの返事が、読める形ではない") from None


def command(prompt, line=None, timeout=900, **_):
    """任意のコマンドの標準入力へ渡し、標準出力を受け取る。"""
    require(line, "--via command には --command が要る")
    args = shlex.split(line, posix=os.name != "nt")
    run = subprocess.run(args, input=prompt, capture_output=True, encoding="utf-8", timeout=timeout)
    require(run.returncode == 0, f"コマンドが失敗した：{run.stderr[-300:]}")
    return dict(text=run.stdout, cost=0, out=None)


VIA = {"claude": claude, "local": local, "command": command}
__all__ = ["Path", "VIA"]
