#!/usr/bin/env bash
# box 唤醒钩子：box 自唤醒后自动跑"每日登录"，触发 linux.do +10。
# 由 simular-box schedule 唤醒触发（box 醒着时），幂等（当天已成功则跳过）。
set -u
export PATH="$HOME/.local/bin:$PATH"
MARK=/workspace/ld_login_done_$(date +%Y%m%d)
if [ -f "$MARK" ]; then
  echo "今日已登录，跳过"; exit 0
fi
cd /workspace
# 确保持久 Chrome 起来
pkill -f "ldprofile" 2>/dev/null; sleep 2
setsid /usr/bin/google-chrome --remote-debugging-port=9444 \
  --user-data-dir=/workspace/ldprofile/userdata \
  --no-first-run --no-default-browser-check --window-size=1400,800 \
  about:blank >/workspace/ldprofile/wake_chrome.log 2>&1 </dev/null &
sleep 10
# 跑登录单元
if python3 /workspace/daily_login.py; then
  echo "daily_login PASS $(date -u)" > "$MARK"
  echo "✓ 每日登录成功 +10 ($(date))"
else
  echo "daily_login FAIL $(date -u)" >> /workspace/ld_login_fail.log
  echo "✗ 每日登录失败（cookie 可能过期，需补登录）"
fi
pkill -f "ldprofile" 2>/dev/null
