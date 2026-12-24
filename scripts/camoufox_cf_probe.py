#!/usr/bin/env python3
"""
Camoufox -> linux.do Cloudflare probe (anonymous only, no login).

Goal: check whether Camoufox (stealth Firefox) can get past linux.do's
Cloudflare challenge from a GitHub-hosted runner.

Verdicts:
  PASS    page title contains "LINUX DO" and shows no CF challenge markers
  BLOCK   challenge markers found (title/body)
  ERROR   browser failed to launch / navigate
"""

import asyncio
import os
import sys
import time

try:
    from camoufox.async_api import AsyncCamoufox
except Exception:  # pragma: no cover
    AsyncCamoufox = None

CF_MARKERS = (
    "just a moment",
    "attention required",
    "access denied",
    "verify you are human",
    "checking your browser",
    "please wait",
    "请稍候",
    "安全验证",
    "challenge",
)
HOME_URL = "https://linux.do/"


def classify(title: str, html: str) -> str:
    t = (title or "").lower()
    h = (html or "").lower()
    if any(m in t for m in CF_MARKERS):
        return "BLOCK"
    if "linux do" in t or "linux.do" in t:
        return "PASS"
    if any(m in h for m in CF_MARKERS):
        return "BLOCK"
    return "UNKNOWN"


def log(msg: str) -> None:
    print(msg, flush=True)


async def run_probe(headless_mode) -> int:
    log(f"launching Camoufox (headless={headless_mode!r}, os=macos, humanize=True)")
    async with AsyncCamoufox(
        headless=headless_mode,
        humanize=True,
        os="macos",
        locale="en-US",
    ) as browser:
        page = await browser.new_page()
        log(f"goto {HOME_URL} ...")
        try:
            await page.goto(HOME_URL, wait_until="commit", timeout=60000)
            log("goto returned")
        except Exception as e:
            log(f"[WARN] goto raised: {e!r}")

        deadline = time.time() + 90
        title = ""
        html = ""
        verdict = "UNKNOWN"
        samples = 0
        challenge_saw = False
        while time.time() < deadline:
            samples += 1
            # 1) cookie-based signal (cheap, no JS evaluation involved)
            try:
                cookies_now = await page.context.cookies()
                names = {c.get("name", "") for c in cookies_now}
                if "cf_clearance" in names:
                    log(f"sample#{samples}: cf_clearance present")
            except Exception:
                pass
            # 2) try short-timeout title read; never block the loop
            try:
                t = await asyncio.wait_for(page.title(), timeout=4)
                if t:
                    title = t
                    verdict = classify(t, "")
                    if samples % 4 == 1:
                        log(f"sample#{samples} title={t!r} verdict={verdict}")
                    if verdict == "PASS":
                        break
            except Exception:
                pass
            await asyncio.sleep(3)

        url = "?"
        try:
            url = page.url
        except Exception:
            pass

        cookies = []
        try:
            cookies = await page.context.cookies()
        except Exception:
            pass
        cookie_names = sorted({c.get("name", "") for c in cookies})

        # cookie-based fallback verdict: CF write-scope clearance cookie delivered
        if verdict != "PASS" and "cf_clearance" in cookie_names:
            verdict = "CHALLENGE_PASSED(cookie)"
        log(f"samples={samples}")

        log("-" * 60)
        log(f"FINAL url    : {url}")
        log(f"FINAL title  : {title!r}")
        log(f"FINAL verdict: {verdict}")
        log(f"html length  : {len(html)}")
        log(f"cookie names : {cookie_names}")
        log(f"body sample  : {html[:400]!r}")
        log("-" * 60)
        return 0 if verdict.startswith("PASS") or verdict.startswith("CHALLENGE_PASSED") else (1 if verdict == "BLOCK" else 2)


def main() -> int:
    log("=" * 60)
    log("Camoufox -> linux.do Cloudflare probe")
    log("=" * 60)
    if AsyncCamoufox is None:
        log("[ERROR] camoufox import failed")
        return 3
    log(f"camoufox imported; DISPLAY={os.environ.get('DISPLAY')!r}")

    mode = os.environ.get("CAMOUFOX_PROBE_HEADLESS", "False")
    mode = False if mode.lower() == "false" else (mode if mode != "true" else True)
    try:
        return asyncio.run(run_probe(mode))
    except Exception as e:
        log(f"[ERROR] probe failed: {e!r}")
        import traceback
        traceback.print_exc()
        return 3


if __name__ == "__main__":
    sys.exit(main())
