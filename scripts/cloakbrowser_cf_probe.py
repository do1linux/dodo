#!/usr/bin/env python3
"""
CloakBrowser 过 Cloudflare 实测探针。

目标：验证「GitHub Actions runner + CloakBrowser（有头 + xvfb）」能否通过
linux.do 的 Cloudflare 人机挑战，拿到真实首页。

判据（三级）：
  PASS  - 页面 title 含 "LINUX DO" 且不含 CF 挑战标记  -> CF 放行
  BLOCK - 页面 title/内容命中 CF 挑战标记                -> CF 拦截
  ERROR - 浏览器起不来 / 网络异常                       -> 环境问题

不做登录、不碰任何账号，纯匿名访问首页。
"""

import os
import sys
import time


CF_MARKERS = (
    "just a moment",
    "attention required",
    "access denied",
    "verify you are human",
    "checking your browser",
    "please wait",
    "请稍候",
    "安全验证",
)

HOME_URL = "https://linux.do/"


def log(msg: str) -> None:
    print(msg, flush=True)


def classify(title: str, html: str) -> str:
    t = (title or "").lower()
    h = (html or "").lower()
    if any(m in t for m in CF_MARKERS):
        return "BLOCK"
    if "linux do" in t:
        return "PASS"
    # 没标题但也可能是 CF 页
    if any(m in h for m in CF_MARKERS):
        return "BLOCK"
    return "UNKNOWN"


def main() -> int:
    log("=" * 60)
    log("CloakBrowser -> linux.do Cloudflare probe")
    log("=" * 60)

    try:
        from cloakbrowser import launch
    except Exception as e:
        log(f"[ERROR] import cloakbrowser failed: {e!r}")
        return 3

    log(f"cloakbrowser imported OK; DISPLAY={os.environ.get('DISPLAY')!r}")

    ctx = None
    try:
        ctx = launch(headless=False, humanize=True)
    except Exception as e:
        log(f"[ERROR] launch headless=False failed: {e!r}")
        try:
            log("fallback: headless=True ...")
            ctx = launch(headless=True, humanize=True)
        except Exception as e2:
            log(f"[ERROR] launch headless=True failed too: {e2!r}")
            return 3

    try:
        page = ctx.new_page()
        log(f"goto {HOME_URL} ...")
        page.goto(HOME_URL, wait_until="domcontentloaded", timeout=90000)
        log(f"initial url={page.url!r}")

        # 给 CF 挑战最多 60s 时间自己过
        deadline = time.time() + 60
        verdict = "UNKNOWN"
        title = ""
        html = ""
        while time.time() < deadline:
            try:
                title = page.title() or ""
                html = page.content() or ""
                verdict = classify(title, html)
                if verdict in ("PASS", "BLOCK"):
                    break
            except Exception as e:
                log(f"  sample err: {e!r}")
            time.sleep(3)

        try:
            title = page.title() or ""
            url = page.url
            html = page.content() or ""
            verdict = classify(title, html)
        except Exception:
            url = page.url if page else ""

        log("-" * 60)
        log(f"FINAL url    : {url}")
        log(f"FINAL title  : {title!r}")
        log(f"FINAL verdict: {verdict}")
        log(f"html length  : {len(html)}")
        log(f"body sample  : {html[:500]!r}")
        log("-" * 60)

        return 0 if verdict == "PASS" else (1 if verdict == "BLOCK" else 2)
    except Exception as e:
        log(f"[ERROR] probe failed: {e!r}")
        return 3
    finally:
        try:
            ctx.close()
        except Exception:
            pass


if __name__ == "__main__":
    sys.exit(main())
