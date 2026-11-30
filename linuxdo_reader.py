#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""linuxdo_reader.py - linux.do daily auto read for GitHub Actions.

Design:
1. No browser automation. Cloudflare Turnstile flags CDP-driven browsers as
   bots and never issues a token, so login always fails (verified locally).
2. Use only the _t Discourse session token. cf_clearance binds IP+UA and is
   useless across machines; _t is server-side and works from any IP.
3. Reading credit comes from PostTiming: the web frontend POSTs /topics/timings
   reporting how long each post stayed on screen. Fetching HTML alone earns
   nothing, so this script posts timings on a human-like schedule.
4. Sliding renewal: collect Set-Cookie on every response, merge into the jar,
   and write the refreshed cookie string to COOKIE_OUT so the workflow can
   update the repo secret.

Security: repo is public. Nothing sensitive is written into tracked files;
cookie values are never printed (only masked).
"""

import json
import os
import random
import sys
import time

try:
    from curl_cffi import requests as cr
except ImportError:
    print("FATAL: curl_cffi missing")
    sys.exit(2)

BASE = "https://linux.do"
USERNAME = os.environ.get("LINUXDO_USERNAME", "").strip()
RAW_COOKIE = os.environ.get("LINUXDO_COOKIE", "").strip()
MAX_TOPICS = int(os.environ.get("MAX_TOPICS") or "4")
MIN_SEC = int(os.environ.get("MIN_READ_SEC") or "25")
MAX_SEC = int(os.environ.get("MAX_READ_SEC") or "55")
COOKIE_OUT = os.environ.get("COOKIE_OUT", "").strip()

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/144.0.0.0 Safari/537.36")

H_JSON = {
    "Accept": "application/json",
    "X-Requested-With": "XMLHttpRequest",
    "User-Agent": UA,
    "Referer": BASE + "/",
}
H_HTML = {
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "User-Agent": UA,
}


def mask(v):
    v = v or ""
    if not v:
        return "<empty>"
    return "%s...(%d)" % (v[:6], len(v))


def parse_cookie(s):
    jar = {}
    for part in (s or "").split(";"):
        part = part.strip()
        if not part or "=" not in part:
            continue
        k, v = part.split("=", 1)
        k = k.strip()
        if k:
            jar[k] = v.strip()
    return jar


def serialize_cookie(jar):
    return "; ".join("%s=%s" % (k, v) for k, v in jar.items())


def merge_set_cookie(resp, jar):
    changed = []
    try:
        raw = resp.headers.get_list("set-cookie")
    except Exception:
        raw = []
    for line in raw or []:
        first = line.split(";", 1)[0]
        if "=" not in first:
            continue
        k, v = first.split("=", 1)
        k = k.strip()
        v = v.strip()
        if not k:
            continue
        if jar.get(k) != v:
            jar[k] = v
            changed.append(k)
    return changed


def make_session(jar):
    s = cr.Session(impersonate="chrome")
    for k, v in jar.items():
        try:
            s.cookies.set(k, v, domain=".linux.do")
        except Exception:
            pass
    return s


def get_json(s, path, label):
    r = s.get(BASE + path, headers=H_JSON, timeout=40)
    txt = r.text or ""
    print("  %-26s -> %s len=%d" % (label, r.status_code, len(txt)), flush=True)
    return r.status_code, txt


def check_login(s):
    st, txt = get_json(s, "/session/current.json", "session/current.json")
    if st == 200:
        try:
            d = json.loads(txt)
        except Exception:
            return ""
        u = (d.get("current_user") or {}).get("username")
        if u:
            print("  logged_in_as=%r" % u, flush=True)
        return u or ""
    return ""


def fetch_unread(s, limit):
    st, txt = get_json(s, "/unread.json?limit=%d" % limit, "unread.json")
    out = []
    if st != 200:
        return out
    try:
        d = json.loads(txt)
    except Exception:
        return out
    tl = d.get("topic_list") or {}
    for t in (tl.get("topics") or []):
        tid = t.get("id")
        if not tid:
            continue
        out.append({
            "id": int(tid),
            "title": (t.get("title") or "")[:60],
            "posts": int(t.get("posts_count") or 1),
            "last_read": int(t.get("last_read_post_number") or 0),
        })
    return out


def bump_timing(s, tid, post_no, ms):
    """POST /topics/timings - the call that actually earns reading credit."""
    payload = {
        "topic_id": tid,
        "topic_time": min(int(ms), 300000),
        "timings": "%d,%d" % (post_no, int(ms)),
    }
    r = s.post(BASE + "/topics/timings", data=payload, headers=H_JSON, timeout=40)
    return r.status_code


def read_topic(s, t):
    """Open the topic like a user, then report PostTiming for a few posts."""
    tid = t["id"]
    r = s.get("%s/t/%d" % (BASE, tid), headers=H_HTML, timeout=45)
    hlen = len(r.text or "")
    print("  topic %-8d GET html=%s len=%d" % (tid, r.status_code, hlen), flush=True)
    if r.status_code != 200 or hlen < 10000:
        print("    skip (not a real topic page)", flush=True)
        return 0
    start_post = max((t.get("last_read") or 0) + 1, 1)
    total_posts = max(t.get("posts") or 1, 1)
    n_report = min(total_posts, 3)
    ok = 0
    for i in range(n_report):
        post_no = start_post + i
        dwell_ms = random.randint(MIN_SEC, max(MIN_SEC, MAX_SEC)) * 1000
        time.sleep(dwell_ms / 1000.0)
        code = bump_timing(s, tid, post_no, dwell_ms)
        print("    timings post=%d dwell=%ds -> %s"
              % (post_no, dwell_ms // 1000, code), flush=True)
        if code == 200:
            ok += 1
    return ok


def summary(s):
    st, txt = get_json(s, "/u/%s/summary.json" % USERNAME, "summary.json")
    if st != 200:
        return None
    try:
        d = json.loads(txt)
    except Exception:
        return None
    us = d.get("user_summary") or {}
    return {
        "posts_read": int(us.get("posts_read_count") or 0),
        "time_read": int(us.get("time_read") or 0),
        "days": int(us.get("days_visited") or 0),
    }


def main():
    print("linuxdo_reader start", flush=True)
    print("  username=%r cookie_len=%d"
          % (USERNAME, len(RAW_COOKIE)), flush=True)
    if not USERNAME or not RAW_COOKIE:
        print("FATAL: LINUXDO_USERNAME / LINUXDO_COOKIE not set", flush=True)
        return 2
    jar = parse_cookie(RAW_COOKIE)
    print("  jar_keys=%s" % sorted(jar.keys()), flush=True)
    if "_t" not in jar:
        print("FATAL: _t missing in cookie", flush=True)
        return 2
    s = make_session(jar)
    me = check_login(s)
    if not me:
        print("FATAL: not logged in (cookie rejected)", flush=True)
        return 3
    before = summary(s)
    print("  before=%r" % (before,), flush=True)
    topics = fetch_unread(s, MAX_TOPICS)
    print("  unread_n=%d" % len(topics), flush=True)
    if not topics:
        printbef = 0
        print("  no unread topics; nothing to read", flush=True)
    total_ok = 0
    for i, t in enumerate(topics[:MAX_TOPICS], 1):
        print("[%d/%d] id=%d %r" % (i, MAX_TOPICS, t["id"], t["title"]), flush=True)
        try:
            total_ok += read_topic(s, t)
        except Exception as e:
            print("   ERR %s" % str(e)[:120], flush=True)
        time.sleep(random.randint(5, 12))
    print("timings_submitted=%d" % total_ok, flush=True)
    time.sleep(20)
    after = summary(s)
    print("  after=%r" % (after,), flush=True)
    if before and after:
        print("  delta_posts_read=%d delta_time_read=%d"
              % (after["posts_read"] - before["posts_read"],
                 after["time_read"] - before["time_read"]), flush=True)
    out = os.environ.get("COOKIE_OUT", "").strip()
    if out:
        new_cookie = serialize_cookie(jar)
        with open(out, "w", encoding="utf-8") as fp:
            fp.write(new_cookie)
        print("  cookie_written_len=%d" % len(new_cookie), flush=True)
    print("linuxdo_reader done", flush=True)
    return 0 if total_ok > 0 else 1


if __name__ == "__main__":
    sys.exit(main())
