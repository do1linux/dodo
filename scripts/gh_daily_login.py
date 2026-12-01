#!/usr/bin/env python3
"""GitHub Actions 侧：用 Simular personal key 调 box MCP，让 box 执行每日登录。"""
import json, os, sys, urllib.request, urllib.error, time
KEY = os.environ.get("SIMULAR_BOX_TOKEN")
BOX_ID = os.environ.get("SIMULAR_BOX_ID", "cb-f4e21da7bd38")
EP = f"https://mcp.box.simular.ai/mcp/{BOX_ID}"
if not KEY:
    print("FAIL: SIMULAR_BOX_TOKEN 未设置"); sys.exit(1)
BOX_CMD = ("cd /workspace && pkill -f ldprofile 2>/dev/null; sleep 2; "
  "setsid /usr/bin/google-chrome --remote-debugging-port=9444 "
  "--user-data-dir=/workspace/ldprofile/userdata --no-first-run "
  "--no-default-browser-check about:blank >/dev/null 2>&1 & sleep 10; "
  "python3 /workspace/daily_login.py; pkill -f ldprofile 2>/dev/null")
def mcp(payload, session=None, timeout=180):
    h = {"Authorization": f"Bearer {KEY}", "Content-Type":"application/json",
         "Accept":"application/json, text/event-stream"}
    if session: h["Mcp-Session-Id"]=session
    req = urllib.request.Request(EP, data=json.dumps(payload).encode(), headers=h, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.headers.get("Mcp-Session-Id"), r.read().decode()
sid, _ = mcp({"jsonrpc":"2.0","id":1,"method":"initialize",
    "params":{"protocolVersion":"2025-06-18","capabilities":{},
              "clientInfo":{"name":"gh-daily-login","version":"1.0"}}})
print(f"[init] session={sid}", flush=True)
mcp({"jsonrpc":"2.0","method":"notifications/initialized"}, session=sid)
t0=time.time()
_, resp = mcp({"jsonrpc":"2.0","id":2,"method":"tools/call",
    "params":{"name":"shell","arguments":{"command":"echo BOX_ALIVE && date -u"}}}, session=sid, timeout=180)
print(f"[probe] {time.time()-t0:.0f}s", flush=True); print("  ", resp[:150], flush=True)
if "BOX_ALIVE" not in resp:
    print("FAIL: box 未唤醒"); sys.exit(1)
_, resp = mcp({"jsonrpc":"2.0","id":3,"method":"tools/call",
    "params":{"name":"shell","arguments":{"command": BOX_CMD}}}, session=sid, timeout=300)
if "PASS" in resp:
    print("\n✓ 每日登录成功（+10 credit）"); print(resp[-300:]); sys.exit(0)
elif "FAIL" in resp:
    print("\n✗ 登录失败（cookie 可能过期）"); print(resp[-300:]); sys.exit(2)
else:
    print("\n? 未知："); print(resp[-400:]); sys.exit(1)
