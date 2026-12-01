#!/usr/bin/env python3
"""每日登录最小单元（最终版）：CDP 打开 /u/roychuan（CF 自动放行 + 登录态渲染）。
成功判据 = 页面 title 含 'Profile - roychuan'（只有登录态才显示该个人页）。
这次页面访问即 linux.do 服务器记一笔每日登录 → +10 credit。"""
import json, time, urllib.request, sys
import websocket

BASE = "http://127.0.0.1:9444"
USER = "roychuan"

def http_json(path, method="GET", body=None):
    req = urllib.request.Request(BASE + path, method=method,
                                 data=(json.dumps(body).encode() if body else None))
    if body: req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=8) as r:
        return json.load(r)

def new_target():
    t = http_json("/json/new?about:blank", method="PUT")
    return t["id"], t["webSocketDebuggerUrl"]

def close_target(tid):
    try: http_json(f"/json/close/{tid}", method="PUT")
    except Exception: pass

class CDP:
    def __init__(self, ws_url):
        self.ws = websocket.create_connection(ws_url, timeout=30)
        self.mid = 0
    def cmd(self, method, params=None, timeout=40, wait=True):
        self.mid += 1; m = self.mid
        self.ws.send(json.dumps({"id": m, "method": method, "params": params or {}}))
        if not wait: return m
        t0 = time.time()
        while time.time() - t0 < timeout:
            msg = json.loads(self.ws.recv())
            if msg.get("id") == m:
                return msg.get("result", {}) if "error" not in msg else {"__err": msg["error"]}
        return {"__timeout": method}
    def eval(self, expr, timeout=30):
        r = self.cmd("Runtime.evaluate",
                     {"expression": expr, "returnByValue": True, "awaitPromise": True}, timeout)
        if isinstance(r, dict) and ("__timeout" in r or "__err" in r): return r
        return r.get("result", {}).get("value", r.get("result"))
    def close(self):
        try: self.ws.close()
        except Exception: pass

def main():
    tid, ws = new_target()
    c = CDP(ws)
    c.cmd("Page.enable"); c.cmd("Runtime.enable")
    print(f"[1] navigate → /u/{USER}（登录态个人页）", flush=True)
    c.cmd("Page.navigate", {"url": f"https://linux.do/u/{USER}"}, timeout=60)
    ok = False
    for i in range(35):
        time.sleep(2)
        rs = c.eval("document.readyState", 12)
        tl = c.eval("document.title", 12)
        if rs == "complete" and tl and "Just a moment" not in str(tl):
            if (USER in str(tl)) and "Just a moment" not in str(tl):
                ok = True
                print(f"    登录态确认 title={tl} @{i}", flush=True)
            else:
                print(f"    ⚠ 非登录态 title={tl}", flush=True)
            break
    print(f"\n=== 每日登录单元: {'PASS（登录态有效，触发 +10）' if ok else 'FAIL（cookie 过期/CF 未放行，需补登录）'} ===")
    c.close(); close_target(tid)
    sys.exit(0 if ok else 1)

if __name__ == "__main__":
    main()
