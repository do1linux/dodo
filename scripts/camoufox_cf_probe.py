#!/usr/bin/env python3
"""
Camoufox -> linux.do 严格验证 probe (anonymous, no login).

验证要点：
  1. 是否拿到 cf_clearance
  2. 是否真正渲染出 linux.do 页面（title 含 LINUX DO / html 非空 / 非 CF 挑战）
  3. 同一 context 内再 requests 一次（复用浏览器 cookie）看是否能取到 HTML
  4. 失败时保存截图/HTML 供取证

判据最终输出（唯一 PASS 条件）：
  PASS        -> 页面已通过 CF 且能取到 linux.do 真实内容（title 或 html 命中）
  CF_COOKIE_ONLY -> 拿到 cf_clearance 但读不到页面内容
  BLOCK       -> 仍停在 CF 挑战页
  ERROR       -> 环境错误
"""
import asyncio
import os
import sys
import time

HOME_URL = "https://linux.do/"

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


def log(msg: str) -> None:
    print(msg, flush=True)


def classify(title: str, html: str) -> str:
    t = (title or "").lower()
    h = (html or "").lower()
    if any(m in t for m in CF_MARKERS):
        return "BLOCK"
    if "linux do" in t or "linux.do" in t:
        return "PASS"
    if h and any(m in h for m in CF_MARKERS) and "linux.do" not in h[:3000]:
        return "BLOCK"
    if h and ("linux.do" in h or "linux do" in h):
        return "PASS"
    return "UNKNOWN"


async def run_once(attempt: int) -> str:
    from camoufox.async_api import AsyncCamoufox

    log(f"===== attempt {attempt} =====")
    async with AsyncCamoufox(
        headless=False,
        humanize=True,
        os="macos",
        locale="en-US",
    ) as browser:
        page = await browser.new_page()
        log(f"goto {HOME_URL} (wait_until=load, timeout=60s) ...")
        try:
            await page.goto(HOME_URL, wait_until="load", timeout=60000)
            log("goto(load) returned")
        except Exception as e:
            log(f"goto(load) raised: {e!r}")

        cf_clearance = False
        title = ""
        html = ""
        verdict = "UNKNOWN"
        deadline = time.time() + 60

        for i in range(1, 25):
            if time.time() > deadline:
                break
            try:
                cookies = await page.context.cookies()
                cf_clearance = any(c.get("name") == "cf_clearance" for c in cookies)
            except Exception as e:
                log(f"cookie read err: {e!r}")
            try:
                title = await asyncio.wait_for(page.title(), timeout=5)
            except Exception as e:
                log(f"title read err: {e!r}")
            try:
                html = await asyncio.wait_for(page.content(), timeout=8)
            except Exception as e:
                log(f"content read err: {e!r}")
            verdict = classify(title, html)
            log(f"s{i}: cf={cf_clearance} title={title!r} html_len={len(html)} verdict={verdict}")
            if verdict == "PASS":
                break
            await asyncio.sleep(3)

        if verdict != "PASS" and cf_clearance:
            verdict = "CF_COOKIE_ONLY"

        # 取证：截图 + html 片段
        try:
            await page.screenshot(path="camoufox_probe_screenshot.png", timeout=15000)
            log("screenshot saved: camoufox_probe_screenshot.png")
        except Exception as e:
            log(f"screenshot err: {e!r}")
        try:
            log(f"html sample: {html[:300]!r}")
        except Exception:
            pass

        # 复用浏览器 cookie 做一次 requests（看非浏览器请求能否取到内容）
        try:
            import urllib.request
            cookies = await page.context.cookies()
            cookie_header = "; ".join(
                f"{c['name']}={c['value']}"
                for c in cookies
                if str(c.get("domain", "")).endswith("linux.do")
            )
            ua = ""
            try:
                ua = await asyncio.wait_for(page.evaluate("navigator.userAgent"), timeout=5)
            except Exception:
                pass
            log(f"cookie names: {sorted(c['name'] for c in cookies if str(c.get('domain','')).endswith('linux.do'))}")
            req = urllib.request.Request(
                HOME_URL,
                headers={
                    "User-Agent": ua or "Mozilla/5.0",
                    "Cookie": cookie_header,
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                },
            )
            try:
                resp = urllib.request.urlopen(req, timeout=30)
                body = resp.read().decode("utf-8", "replace")
                low = body.lower()
                log(f"HTTP follow-up: status={resp.status} len={len(body)}")
                if "just a moment" in low:
                    log("HTTP follow-up: STILL_CHALLENGED")
                elif "linux do" in low or "linux.do" in low:
                    log("HTTP follow-up: REAL_HTML_OK")
                else:
                    log(f"HTTP follow-up: html sample={body[:200]!r}")
            except Exception as e:
                log(f"HTTP follow-up err: {e!r}")
        except Exception as e:
            log(f"follow-up err: {e!r}")

        return verdict


def main() -> int:
    log("=" * 60)
    log("Camoufox -> linux.do STRICT probe")
    log("=" * 60)
    mode = os.environ.get("PROBE_ATTEMPTS", "2")
    attempts = max(1, int(mode))

    results = []
    for n in range(1, attempts + 1):
        try:
            v = asyncio.run(run_once(n))
        except Exception as e:
            log(f"[ERROR] attempt {n}: {e!r}")
            import traceback
            traceback.print_exc()
            v = "ERROR"
        results.append(v)
        log(f">>> attempt {n} verdict: {v}")

    log("=" * 60)
    log(f"ALL VERDICTS: {results}")
    log("=" * 60)

    if any(v == "PASS" for v in results):
        return 0
    if any(v == "CF_COOKIE_ONLY" for v in results):
        return 1
    if all(v == "BLOCK" for v in results):
        return 2
    return 3


if __name__ == "__main__":
    sys.exit(main())
