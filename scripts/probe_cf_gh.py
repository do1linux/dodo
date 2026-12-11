#!/usr/bin/env python3
"""一次性探针：测 GH runner 出网是否被 Cloudflare 拦。"""
import json
import urllib.request


def main():
    print("=== runner IP ===")
    try:
        print(urllib.request.urlopen("https://api.ipify.org", timeout=15).read().decode())
    except Exception as e:
        print("ip err:", e)
    try:
        info = json.load(urllib.request.urlopen("https://ipinfo.io/json", timeout=15))
        print("org:", info.get("org"), "| city:", info.get("city"), "|", info.get("country"))
    except Exception as e:
        print("ipinfo err:", e)

    from curl_cffi import requests as creq
    print("\n=== curl_cffi 匿名请求（impersonate=chrome）===")
    for url in ("https://linux.do/",
                "https://linux.do/u/roychuan",
                "https://linux.do/my/preferences"):
        try:
            r = creq.get(url, impersonate="chrome", timeout=30, allow_redirects=False)
            body = r.text[:4000].lower()
            cf = any(k in body for k in ("just a moment", "cf-chl", "challenge-platform",
                                         "attention required", "turnstile", "\u8bf7\u7a0d\u5019"))
            print("%-40s status=%s len=%d cf=%s loc=%s" % (
                url, r.status_code, len(r.content), cf,
                (r.headers.get("location") or "")[:60]))
        except Exception as e:
            print("%-40s EXC %s" % (url, e))

    print("\n=== plain urllib（无 TLS 伪装，对照）===")
    for url in ("https://linux.do/", "https://linux.do/my/preferences"):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            r = urllib.request.urlopen(req, timeout=20)
            print("%-40s status=%s len=%d" % (url, r.status, len(r.read())))
        except Exception as e:
            print("%-40s EXC %s" % (url, str(e)[:80]))


if __name__ == "__main__":
    main()
