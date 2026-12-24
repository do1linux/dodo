#!/usr/bin/env python3
"""
Strict Camoufox -> linux.do probe.

Steps:
  1. Launch Camoufox (headed via xvfb, os=macos, humanize=True)
  2. Goto https://linux.do/
  3. Wait for cf_clearance cookie (CF challenge passed)
  4. Use the SAME UA + cf_clearance + cookies to GET https://linux.do/
     via plain requests (mimic a follow-up HTTP call) and check the body:
       - contains "LINUX DO" (or linux.do) title  => REAL_PASS
       - contains CF challenge marker            => STILL_BLOCKED
  5. Also try reading page title via Playwright with a short timeout
"""
import asyncio
import os
import sys
import time

async def main() -> int:
    from camoufox.async_api import AsyncCamoufox
    import urllib.request

    print("=" * 60, flush=True)
    print("STRICT Camoufox -> linux.do probe", flush=True)
    print("=" * 60, flush=True)

    async with AsyncCamoufox(headless=False, humanize=True, os="macos", locale="en-US") as browser:
        page = await browser.new_page()
        print("goto linux.do ...", flush=True)
        try:
            await page.goto("https://linux.do/", wait_until="commit", timeout=60000)
        except Exception as e:
            print("goto err:", repr(e), flush=True)

        clearance = None
        deadline = time.time() + 90
        while time.time() < deadline:
            try:
                cookies = await page.context.cookies()
                for c in cookies:
                    if c.get("name") == "cf_clearance":
                        clearance = c
                if clearance:
                    print("cf_clearance obtained at", time.strftime("%H:%M:%S"), flush=True)
                    break
            except Exception:
                pass
            await asyncio.sleep(3)

        if not clearance:
            print("VERDICT: NO_CLEARANCE (CF never gave clearance)", flush=True)
            return 1

        print("cf_clearance keys:", {k: clearance.get(k) for k in ("domain", "path", "secure", "httpOnly", "sameSite")}, flush=True)

        # Now fetch linux.do with plain HTTP using the clearance cookie + Camoufox UA
        ua = ""
        try:
            ua = await page.evaluate("navigator.userAgent")
        except Exception as e:
            print("ua eval err:", repr(e), flush=True)
        print("UA:", ua[:120], flush=True)

        cookie_header = "; ".join(f"{c['name']}={c['value']}" for c in await page.context.cookies() if c.get("domain", "").endswith("linux.do"))
        print("cookie names sent:", sorted(c["name"] for c in await page.context.cookies() if c.get("domain", "").endswith("linux.do")), flush=True)

        req = urllib.request.Request("https://linux.do/", headers={"User-Agent": ua, "Cookie": cookie_header, "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8", "Accept-Language": "en-US,en;q=0.5"})
        try:
            resp = urllib.request.urlopen(req, timeout=30)
            body = resp.read().decode("utf-8", "replace")
            print("HTTP status:", resp.status, "len:", len(body), flush=True)
            low = body.lower()
            if "just a moment" in low or "checking your browser" in low or "cf-mitigated" in low:
                print("VERDICT: CLEARANCE_OK_BUT_HTTP_STILL_CHALLENGED", flush=True)
                return 2
            if "linux do" in low or "linux.do" in low:
                print("VERDICT: REAL_PASS  (got linux.do HTML via plain HTTP)", flush=True)
                print("body sample:", body[:300].replace("\n", " ")[:300], flush=True)
                return 0
            print("VERDICT: UNKNOWN_HTML", flush=True)
            print("body sample:", body[:300].replace("\n", " ")[:300], flush=True)
            return 2
        except Exception as e:
            print("HTTP fetch err:", repr(e), flush=True)
            return 2
        finally:
            try:
                print("page title now:", repr(await asyncio.wait_for(page.title(), timeout=5)), flush=True)
            except Exception as e:
                print("title read err:", repr(e), flush=True)

if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
