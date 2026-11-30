#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rotate_secret.py - write the refreshed linux.do cookie back to a repo secret.

Called by the workflow after linuxdo_reader.py writes COOKIE_OUT.
Requires a PAT (repo Secrets: write) in GH_PAT, and secret name LINUXDO_COOKIE.

If GH_PAT or COOKIE_OUT is absent this exits 0 without change: rotation is
best-effort, a failure here must not fail the reading job.
"""

import base64
import json
import os
import sys
import urllib.request

try:
    from nacl import encoding, public
except ImportError:
    print("skip: PyNaCl not installed")
    sys.exit(0)

PAT = os.environ.get("GH_PAT", "").strip()
REPO = os.environ.get("GH_REPO", "").strip()
NAME = os.environ.get("SECRET_NAME", "LINUXDO_COOKIE").strip()
COOKIE_OUT = os.environ.get("COOKIE_OUT", "/tmp/linuxdo_cookie_out.txt").strip()
API = "https://api.github.com"


def api(path, method="GET", body=None):
    url = API + path
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Authorization", "Bearer " + PAT)
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("X-GitHub-Api-Version", "2022-11-28")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=30) as r:
        raw = r.read().decode("utf-8")
    return json.loads(raw) if raw.strip() else {}


def sealed(value, pub_b64):
    pk = public.PublicKey(base64.b64decode(pub_b64), encoding.RawEncoder)
    box = public.SealedBox(pk)
    enc = box.encrypt(value.encode("utf-8"))
    return base64.b64encode(enc).decode("ascii")


def main():
    if not PAT or not REPO:
        print("skip: GH_PAT or GH_REPO missing")
        return 0
    if not os.path.exists(COOKIE_OUT):
        print("skip: %s not found (reader wrote nothing)" % COOKIE_OUT)
        return 0
    with open(COOKIE_OUT, encoding="utf-8") as f:
        cookie = f.read().strip()
    if "_t=" not in cookie:
        print("skip: refreshed cookie has no _t, refusing to overwrite")
        return 0
    print("rotating secret %s from %s char cookie" % (NAME, len(cookie)))
    try:
        key = api("/repos/%s/actions/secrets/public-key" % REPO)
    except Exception as e:
        print("skip: cannot fetch public-key: %s" % str(e)[:120])
        return 0
    key_id = key.get("key_id")
    key_val = key.get("key")
    if not key_id or not key_val:
        print("skip: public-key payload incomplete")
        return 0
    try:
        enc_val = sealed(cookie, key_val)
    except Exception as e:
        print("skip: seal failed: %s" % str(e)[:120])
        return 0
    try:
        api("/repos/%s/actions/secrets/%s" % (REPO, NAME),
            method="PUT",
            body={"encrypted_value": enc_val, "key_id": key_id})
        print("secret %s updated" % NAME)
    except Exception as e:
        print("skip: PUT failed: %s" % str(e)[:160])
    return 0


if __name__ == "__main__":
    sys.exit(main())

