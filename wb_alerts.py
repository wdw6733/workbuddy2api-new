# -*- coding: utf-8 -*-
"""wb_alerts.py — 告警 webhook + 上游劣化滑窗 + 积分到期提醒。

借鉴 misakano7545/workbuddy2api-panel 的三件运维能力，用本仓的形状重写：
- 告警出口：环境变量 WB_ALERT_WEBHOOK（POST JSON {"text": ...}，兼容
  PushPlus/飞书/企微的通用 text 形状由接收端适配）；未配置则只写日志。
- 上游劣化滑窗：5 分钟窗内请求 >=20 且（耗时>=8s 占比>=30% 或 5xx 占比
  >=10%）时发一条聚合告警，30 分钟内不重复。
- 积分到期提醒：后台线程每小时扫账号，积分包 3 天内到期且有剩余时提醒，
  同一账号同一到期档位只提醒一次（状态落盘，重启不重发）。
"""
import json
import os
import threading
import time
import urllib.request
from collections import deque

WEBHOOK_ENV = "WB_ALERT_WEBHOOK"
PUSHPLUS_TOKEN_ENV = "WB_ALERT_PUSHPLUS_TOKEN"
_log = lambda msg: None


def set_logger(fn):
    global _log
    _log = fn or (lambda msg: None)


def send_alert(text):
    _log("[告警] %s" % text)
    token = str(os.environ.get(PUSHPLUS_TOKEN_ENV) or "").strip()
    url = str(os.environ.get(WEBHOOK_ENV) or "").strip()
    if token:
        url = "https://www.pushplus.plus/send"
        payload = {"token": token, "title": "WorkBuddy 网关告警",
                   "content": text}
    elif url:
        payload = {"text": text}
    else:
        return False
    try:
        req = urllib.request.Request(
            url, data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=10) as resp:
            return 200 <= resp.status < 300
    except Exception as exc:
        _log("[告警] webhook 发送失败: %s" % exc)
        return False


class DegradationTracker:
    """5 分钟滑窗劣化检测；record() 由请求完成路径调用。"""

    WINDOW = 300.0
    MIN_SAMPLES = 20
    SLOW_MS = 8000.0
    SLOW_RATIO = 0.30
    ERR_RATIO = 0.10
    COOLDOWN = 1800.0

    def __init__(self):
        self._events = deque()  # (ts, elapsed_ms, is_5xx)
        self._lock = threading.Lock()
        self._last_alert = -1e18

    def record(self, elapsed_ms, status=200, now=None):
        if elapsed_ms is None:
            return
        now = time.time() if now is None else now
        with self._lock:
            self._events.append((now, float(elapsed_ms), int(status or 200) >= 500))
            while self._events and now - self._events[0][0] > self.WINDOW:
                self._events.popleft()
            n = len(self._events)
            if n < self.MIN_SAMPLES or now - self._last_alert < self.COOLDOWN:
                return
            slow = sum(1 for _, e, _ in self._events if e >= self.SLOW_MS)
            errs = sum(1 for _, _, bad in self._events if bad)
            if slow / n >= self.SLOW_RATIO or errs / n >= self.ERR_RATIO:
                self._last_alert = now
                send_alert(
                    "上游劣化：近5分钟 %d 个请求，慢请求(>=8s) %d 个(%.0f%%)，"
                    "5xx %d 个(%.0f%%)" % (n, slow, slow * 100.0 / n,
                                           errs, errs * 100.0 / n))


TRACKER = DegradationTracker()


class CreditExpiryReminder(threading.Thread):
    """积分包到期前 3 天提醒；状态落盘防重启重发。"""

    LEAD_DAYS = 3.0
    INTERVAL = 3600.0

    def __init__(self, pool):
        super().__init__(daemon=True, name="credit-expiry-reminder")
        self.pool = pool
        self._wake = threading.Event()

    def _state_path(self):
        return os.path.join(self.pool.dir, "credit-expiry-reminded.json")

    def _load(self):
        try:
            with open(self._state_path(), encoding="utf-8") as fh:
                data = json.load(fh)
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _save(self, state):
        try:
            tmp = self._state_path() + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(state, fh)
            os.replace(tmp, self._state_path())
        except Exception:
            pass

    def scan_once(self):
        state = self._load()
        changed = False
        for account in list(getattr(self.pool, "accounts", []) or []):
            try:
                days = account.soonest_expiring_days()
                remain = account.soonest_expiring_remain()
            except Exception:
                continue
            if days is None or remain is None or days > self.LEAD_DAYS:
                continue
            # 同一账号同一「到期日档位」只提醒一次；天数取整作档位键。
            key = "%s:%d" % (account.uid, int(days))
            if state.get(key):
                continue
            state[key] = int(time.time())
            changed = True
            send_alert("积分到期提醒：账号 %s 有 %.0f 积分将在 %.1f 天后到期，"
                       "请优先使用" % (account.uid, remain, days))
        if changed:
            self._save(state)

    def run(self):
        self._wake.wait(timeout=60)
        while True:
            try:
                self.scan_once()
            except Exception as exc:
                _log("[告警] 积分到期扫描失败: %s" % exc)
            self._wake.wait(timeout=self.INTERVAL)
            self._wake.clear()
