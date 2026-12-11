#!/usr/bin/env python3
"""GitHub Actions 侧：用 Simular personal key 调 box MCP，让 box 执行每日登录。

2026-12-11 改：不再内联 Chrome 启动命令，改为调用 box 上的 ld_wake_hook.sh。
理由：box 侧已有统一实现（curl_cffi 免浏览器快路径 / CF 过盾 / 失败重试 /
      优雅关闭落盘 / cookie jar 刷新）。GH 内联一套会与 box 侧漂移，
      历史上这套内联命令就落后于 box（无过盾、无重试、硬杀 Chrome 不落盘）。
成功判定：解析 box 输出中的 RESULT=PASS。
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request

KEY = os.environ.get("SIMULAR_BOX_TOKEN")
BOX_ID = os.environ.get("SIMULAR_BOX_ID", "cb-f4e21da7bd38")
EP = f"https://mcp.box.simular.ai/mcp/{BOX_ID}"
if not KEY:
    print("FAIL: SIMULAR_BOX_TOKEN 未设置")
    sys.exit(1)

# 单一源：调用 box 上的统一 hook（幂等，今日已登录会直接 RESULT=PASS）
BOX_CMD = "bash /workspace/ld_wake_hook.sh"


def mcp(payload, session=None, timeout=180):
    h = {
        "Authorization": f"Bearer {KEY}",
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }
    if session:
        h["Mcp-Session-Id"] = session
    req = urllib.request.Request(
        EP, data=json.dumps(payload).encode(), headers=h, method="POST"
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.headers.get("Mcp-Session-Id"), r.read().decode()


sid, _ = mcp({
    "jsonrpc": "2.0", "id": 1, "method": "initialize",
    "params": {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "gh-daily-login", "version": "2.0"},
    },
})
print(f"[init] session={sid}", flush=True)
mcp({"jsonrpc": "2.0", "method": "notifications/initialized"}, session=sid)

t0 = time.time()
_, resp = mcp({
    "jsonrpc": "2.0", "id": 2, "method": "tools/call",
    "params": {"name": "shell", "arguments": {"command": "echo BOX_ALIVE && date -u"}},
}, session=sid, timeout=180)
print(f"[probe] {time.time() - t0:.0f}s", flush=True)
print("  ", resp[:150], flush=True)
if "BOX_ALIVE" not in resp:
    print("FAIL: box 未唤醒")
    sys.exit(1)

t0 = time.time()
_, resp = mcp({
    "jsonrpc": "2.0", "id": 3, "method": "tools/call",
    "params": {"name": "shell", "arguments": {"command": BOX_CMD}},
}, session=sid, timeout=540)
print(f"[login] {time.time() - t0:.0f}s", flush=True)
print(resp[-700:], flush=True)

if "RESULT=PASS" in resp:
    print("\n✓ 每日登录成功（+10 credit）")
    sys.exit(0)
if "RESULT=FAIL" in resp:
    print("\n✗ 登录失败（cookie 可能失效，或 CF 需人工过盾）")
    sys.exit(2)
print("\n? 未知结果（未见 RESULT= 标记）")
sys.exit(1)
