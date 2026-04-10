#!/usr/bin/env python3
"""
小米手环心率持续监测器（插件架构版）

功能：
- 自动扫描 + 连接 + 订阅心率通知
- 断线自动重连
- 心率异常检测（可配置范围）
- 插件化通知后端（接口简单，易于扩展）
- 心率数据写入文件，供外部程序读取

通知接口设计：
- 所有通知后端实现 notify(title, message, level, extra_data)
- level: "info" / "warning" / "critical"
- extra_data: dict，包含 hr, timestamp, history 等

使用方法：
  python3 miband9pro_hr_monitor.py [--hr-min 50] [--hr-max 150] [--data-file hr_data.jsonl]
"""
import asyncio
import json
import os
import sys
import time
import threading
from abc import ABC, abstractmethod
from pathlib import Path
from datetime import datetime
from typing import Any, Dict, List, Optional

from bleak import BleakScanner, BleakClient

# ─── 常量 ──────────────────────────────────────────────
HRS_UUID = "0000180d-0000-1000-8000-00805f9b34fb"
HRM_UUID = "00002a37-0000-1000-8000-00805f9b34fb"
DEFAULT_HR_MIN = 50
DEFAULT_HR_MAX = 150
DATA_FILE = Path(__file__).parent / "hr_data.jsonl"


# ═══════════════════════════════════════════════════════
#  通知后端抽象层
# ═══════════════════════════════════════════════════════

class NotifyBackend(ABC):
    """通知后端基类，所有后端必须实现 notify 方法"""

    @abstractmethod
    def notify(self, title: str, message: str, level: str = "info",
               extra_data: Optional[Dict[str, Any]] = None):
        """
        发送通知

        Args:
            title: 通知标题
            message: 通知内容
            level: 通知级别 "info" / "warning" / "critical"
            extra_data: 附加数据，包含 hr, timestamp, history 等
        """
        ...

    @abstractmethod
    def name(self) -> str:
        ...


class ConsoleBackend(NotifyBackend):
    """控制台输出通知（默认后端，始终启用）"""

    def notify(self, title: str, message: str, level: str = "info",
               extra_data: Optional[Dict] = None):
        icons = {"info": "ℹ", "warning": "⚠", "critical": "🚨"}
        icon = icons.get(level, "•")
        ts = datetime.now().strftime("%H:%M:%S")
        print(f"\n{icon} [{ts}] [{level.upper()}] {title}: {message}")
        if extra_data:
            hr = extra_data.get("hr")
            history = extra_data.get("history", [])
            if history:
                recent = [h["hr"] for h in history[-5:]]
                print(f"  最近心率: {recent}")

    def name(self) -> str:
        return "console"


class MacNotificationBackend(NotifyBackend):
    """macOS 原生桌面通知 (osascript)"""

    def notify(self, title: str, message: str, level: str = "info",
               extra_data: Optional[Dict] = None):
        # 转义双引号和反斜杠
        title_safe = title.replace('"', '\\"').replace("\\", "\\\\")
        msg_safe = message.replace('"', '\\"').replace("\\", "\\\\")
        sound = "" if level == "info" else ' sound name "Glass"'
        cmd = f'display notification "{msg_safe}" with title "{title_safe}"{sound}'
        try:
            os.system(f"osascript -e '{cmd}' 2>/dev/null &")
        except Exception:
            pass

    def name(self) -> str:
        return "mac_notification"


class HTTPWebhookBackend(NotifyBackend):
    """HTTP Webhook 后端，可用于对接 OpenClaw / Hermes Agent / 自定义服务

    POST JSON 到指定 URL:
    {
        "title": "...",
        "message": "...",
        "level": "critical",
        "hr": 160,
        "timestamp": "2026-04-10T23:10:00",
        "history": [{"hr": 158, "ts": "..."}, ...]
    }
    """

    def __init__(self, url: str, headers: Optional[Dict[str, str]] = None):
        self.url = url
        self.headers = headers or {}

    def notify(self, title: str, message: str, level: str = "info",
               extra_data: Optional[Dict] = None):
        try:
            import urllib.request
            payload = {
                "title": title,
                "message": message,
                "level": level,
                "timestamp": datetime.now().isoformat(),
                **(extra_data or {}),
            }
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            req = urllib.request.Request(
                self.url,
                data=body,
                headers={"Content-Type": "application/json", **self.headers},
                method="POST",
            )
            # 非阻塞发送
            threading.Thread(
                target=urllib.request.urlopen,
                args=(req,),
                kwargs={"timeout": 5},
                daemon=True,
            ).start()
        except Exception as e:
            print(f"[!] Webhook 发送失败: {e}")

    def name(self) -> str:
        return "http_webhook"


class ExecBackend(NotifyBackend):
    """执行外部命令后端，可用于对接任意脚本

    环境变量注入:
      NOTIFY_TITLE, NOTIFY_MESSAGE, NOTIFY_LEVEL, NOTIFY_HR, NOTIFY_DATA
    """

    def __init__(self, command: str):
        self.command = command

    def notify(self, title: str, message: str, level: str = "info",
               extra_data: Optional[Dict] = None):
        try:
            env = os.environ.copy()
            env["NOTIFY_TITLE"] = title
            env["NOTIFY_MESSAGE"] = message
            env["NOTIFY_LEVEL"] = level
            env["NOTIFY_HR"] = str(extra_data.get("hr", "")) if extra_data else ""
            env["NOTIFY_DATA"] = json.dumps(extra_data or {}, ensure_ascii=False)
            # 非阻塞执行
            threading.Thread(
                target=os.system,
                args=(f'{self.command} 2>/dev/null &',),
                daemon=True,
            ).start()
        except Exception as e:
            print(f"[!] Exec 通知失败: {e}")

    def name(self) -> str:
        return "exec"


class CompositeBackend(NotifyBackend):
    """组合多个后端"""

    def __init__(self, backends: List[NotifyBackend]):
        self.backends = backends

    def notify(self, title: str, message: str, level: str = "info",
               extra_data: Optional[Dict] = None):
        for backend in self.backends:
            try:
                backend.notify(title, message, level, extra_data)
            except Exception as e:
                print(f"[!] 后端 {backend.name()} 通知失败: {e}")

    def name(self) -> str:
        return "composite[" + ", ".join(b.name() for b in self.backends) + "]"


# ═══════════════════════════════════════════════════════
#  心率数据管理
# ═══════════════════════════════════════════════════════

class HeartRateStore:
    """心率数据存储，写入 JSONL 文件 + 维护内存历史"""

    def __init__(self, data_file: Path = DATA_FILE, max_memory: int = 3600):
        self.data_file = data_file
        self.max_memory = max_memory
        self.history: List[Dict] = []
        self._lock = threading.Lock()

    def append(self, hr: int) -> Dict:
        entry = {
            "hr": hr,
            "ts": datetime.now().isoformat(),
            "epoch": time.time(),
        }
        with self._lock:
            self.history.append(entry)
            if len(self.history) > self.max_memory:
                self.history = self.history[-self.max_memory:]
            # 追加写入文件
            try:
                with open(self.data_file, "a", encoding="utf-8") as f:
                    f.write(json.dumps(entry, ensure_ascii=False) + "\n")
            except Exception:
                pass
        return entry

    def get_recent(self, n: int = 60) -> List[Dict]:
        with self._lock:
            return self.history[-n:]

    def get_stats(self, seconds: int = 300) -> Dict:
        """获取最近 N 秒的统计"""
        cutoff = time.time() - seconds
        with self._lock:
            recent = [h for h in self.history if h["epoch"] >= cutoff]
        if not recent:
            return {"count": 0, "min": None, "max": None, "avg": None}
        hrs = [h["hr"] for h in recent]
        return {
            "count": len(recent),
            "min": min(hrs),
            "max": max(hrs),
            "avg": round(sum(hrs) / len(hrs), 1),
        }


# ═══════════════════════════════════════════════════════
#  心率异常检测器
# ═══════════════════════════════════════════════════════

class HeartRateAlertChecker:
    """心率异常检测，带冷却时间防止重复通知"""

    def __init__(self, hr_min: int = DEFAULT_HR_MIN, hr_max: int = DEFAULT_HR_MAX,
                 cooldown: float = 60.0, sustained_seconds: float = 5.0):
        self.hr_min = hr_min
        self.hr_max = hr_max
        self.cooldown = cooldown  # 同类告警冷却时间
        self.sustained_seconds = sustained_seconds  # 持续异常多久才告警
        self._last_alert_time: Dict[str, float] = {}
        self._anomaly_start: Optional[float] = None
        self._last_anomaly_type: Optional[str] = None

    def check(self, hr: int, store: HeartRateStore) -> Optional[Dict]:
        """检查心率是否异常，返回告警信息或 None"""
        now = time.time()

        is_low = hr < self.hr_min
        is_high = hr > self.hr_max
        is_normal = not is_low and not is_high

        if is_normal:
            self._anomaly_start = None
            self._last_anomaly_type = None
            return None

        anomaly_type = "low" if is_low else "high"

        # 如果异常类型变了，重置计时
        if anomaly_type != self._last_anomaly_type:
            self._anomaly_start = now
            self._last_anomaly_type = anomaly_type

        # 检查是否持续了足够久
        if self._anomaly_start is None:
            self._anomaly_start = now

        elapsed = now - self._anomaly_start
        if elapsed < self.sustained_seconds:
            return None

        # 冷却检查
        last_alert = self._last_alert_time.get(anomaly_type, 0)
        if now - last_alert < self.cooldown:
            return None

        self._last_alert_time[anomaly_type] = now
        stats = store.get_stats(300)
        return {
            "type": anomaly_type,
            "hr": hr,
            "threshold": self.hr_min if is_low else self.hr_max,
            "duration": round(elapsed, 1),
            "stats_5min": stats,
            "history": store.get_recent(30),
        }


# ═══════════════════════════════════════════════════════
#  主监测循环
# ═══════════════════════════════════════════════════════

class MiBandHRCallback:
    """BLE 心率通知回调"""

    def __init__(self, store: HeartRateStore, alert_checker: HeartRateAlertChecker,
                 notifier: NotifyBackend):
        self.store = store
        self.alert_checker = alert_checker
        self.notifier = notifier
        self.last_hr = None
        self.hr_count = 0

    def __call__(self, sender, data):
        if len(data) < 2:
            return
        flags = data[0]
        hr = data[1] | ((data[2] << 8) if (flags & 1) and len(data) >= 3 else 0)

        entry = self.store.append(hr)
        self.last_hr = hr
        self.hr_count += 1

        # 控制台实时显示
        ts = datetime.now().strftime("%H:%M:%S")
        # 每 20 条打印一次，避免刷屏
        if self.hr_count % 20 == 1:
            sys.stderr.write(f"  [{ts}] ♥ {hr} bpm  (共 {self.hr_count} 条)\n")
            sys.stderr.flush()

        # 异常检测
        alert = self.alert_checker.check(hr, self.store)
        if alert:
            if alert["type"] == "high":
                title = f"心率过高: {alert['hr']} bpm"
                message = (f"持续 {alert['duration']}s 超过 {alert['threshold']} bpm\n"
                           f"近5分钟: {alert['stats_5min']}")
                level = "critical"
            else:
                title = f"心率过低: {alert['hr']} bpm"
                message = (f"持续 {alert['duration']}s 低于 {alert['threshold']} bpm\n"
                           f"近5分钟: {alert['stats_5min']}")
                level = "warning"

            self.notifier.notify(title, message, level, alert)


async def scan_and_connect(timeout: float = 15.0) -> Optional[Any]:
    """扫描并找到带 HRS 的设备"""
    target = None

    def on_detect(dev, adv):
        nonlocal target
        uuids = [str(u).lower() for u in (adv.service_uuids or [])]
        if HRS_UUID in uuids and target is None:
            target = dev

    scanner = BleakScanner(detection_callback=on_detect)
    await scanner.start()
    for _ in range(int(timeout * 2)):
        await asyncio.sleep(0.5)
        if target:
            break
    await scanner.stop()
    return target


async def monitor_loop(store: HeartRateStore, alert_checker: HeartRateAlertChecker,
                       notifier: NotifyBackend, reconnect_delay: float = 5.0):
    """持续监测主循环，自动重连"""

    console = ConsoleBackend()

    while True:
        console.notify("扫描设备", "寻找心率广播设备 ...", "info")

        target = await scan_and_connect(timeout=15.0)
        if not target:
            console.notify("扫描失败", f"{reconnect_delay:.0f}s 后重试", "warning")
            await asyncio.sleep(reconnect_delay)
            continue

        name = target.name or target.address
        console.notify("已找到", f"{name}，正在连接 ...", "info")

        try:
            async with BleakClient(target, timeout=15.0) as client:
                if not client.is_connected:
                    raise ConnectionError("连接失败")

                console.notify("已连接", f"{name} — 开始接收心率", "info")

                # 找心率特征
                hr_char = None
                for svc in client.services:
                    for c in svc.characteristics:
                        if str(c.uuid).lower() == HRM_UUID:
                            hr_char = c
                            break
                    if hr_char:
                        break

                if not hr_char:
                    console.notify("错误", "未找到心率特征 0x2A37", "warning")
                    await asyncio.sleep(reconnect_delay)
                    continue

                # 创建回调
                cb = MiBandHRCallback(store, alert_checker, notifier)
                await client.start_notify(HRM_UUID, cb)

                # 启动时通知
                notifier.notify(
                    "心率监测已启动",
                    f"设备: {name} | 范围: {alert_checker.hr_min}-{alert_checker.hr_max} bpm",
                    "info",
                )

                # 保持连接
                while client.is_connected:
                    await asyncio.sleep(1)

        except asyncio.TimeoutError:
            console.notify("连接超时", f"{reconnect_delay:.0f}s 后重连", "warning")
        except PermissionError:
            console.notify("权限错误", "系统设置 > 隐私与安全性 > 蓝牙 > 授予权限", "critical")
            break
        except Exception as e:
            console.notify("连接断开", f"{type(e).__name__}: {e}，{reconnect_delay:.0f}s 后重连", "warning")
        finally:
            await asyncio.sleep(reconnect_delay)


def build_backends(args) -> NotifyBackend:
    """根据命令行参数构建通知后端"""
    backends: List[NotifyBackend] = []

    # Console 始终启用
    backends.append(ConsoleBackend())

    # macOS 桌面通知
    if args.mac_notify:
        backends.append(MacNotificationBackend())

    # HTTP Webhook
    if args.webhook_url:
        headers = {}
        if args.webhook_header:
            for h in args.webhook_header:
                k, v = h.split("=", 1)
                headers[k] = v
        backends.append(HTTPWebhookBackend(args.webhook_url, headers))

    # Exec 外部命令
    if args.exec_cmd:
        backends.append(ExecBackend(args.exec_cmd))

    if len(backends) == 1:
        return backends[0]
    return CompositeBackend(backends)


def main():
    import argparse

    p = argparse.ArgumentParser(description="小米手环心率持续监测器")
    p.add_argument("--hr-min", type=int, default=DEFAULT_HR_MIN, help=f"心率下限，默认 {DEFAULT_HR_MIN}")
    p.add_argument("--hr-max", type=int, default=DEFAULT_HR_MAX, help=f"心率上限，默认 {DEFAULT_HR_MAX}")
    p.add_argument("--cooldown", type=float, default=60.0, help="同类告警冷却时间（秒），默认 60")
    p.add_argument("--sustained", type=float, default=5.0, help="持续异常多久才告警（秒），默认 5")
    p.add_argument("--reconnect-delay", type=float, default=5.0, help="断线重连间隔（秒），默认 5")
    p.add_argument("--data-file", type=str, default=str(DATA_FILE), help=f"数据文件路径，默认 {DATA_FILE}")

    # 通知后端选项
    p.add_argument("--mac-notify", action="store_true", help="启用 macOS 桌面通知")
    p.add_argument("--webhook-url", type=str, help="HTTP Webhook URL（异常时 POST JSON）")
    p.add_argument("--webhook-header", type=str, action="append", help="Webhook 请求头，如 'Authorization=Bearer xxx'")
    p.add_argument("--exec-cmd", type=str, help="外部命令通知（异常时执行，环境变量见文档）")

    args = p.parse_args()

    # 构建组件
    store = HeartRateStore(data_file=Path(args.data_file))
    alert_checker = HeartRateAlertChecker(
        hr_min=args.hr_min, hr_max=args.hr_max,
        cooldown=args.cooldown, sustained_seconds=args.sustained,
    )
    notifier = build_backends(args)

    # 打印启动信息
    pfx = "=" * 55
    for line in [
        pfx,
        "  小米手环心率持续监测器",
        f"  正常范围: {args.hr_min} - {args.hr_max} bpm",
        f"  持续异常 {args.sustained}s 后告警，冷却 {args.cooldown}s",
        f"  通知后端: {notifier.name()}",
        f"  数据文件: {args.data_file}",
        pfx,
        "",
        "  前置条件：",
        "    1. 手环开启心率广播",
        "    2. 关闭手机蓝牙",
        "    3. 手环戴好贴紧皮肤",
        "    4. Ctrl+C 退出",
        "",
    ]:
        sys.stderr.write(line + "\n")
    sys.stderr.flush()

    try:
        asyncio.run(monitor_loop(store, alert_checker, notifier, args.reconnect_delay))
    except KeyboardInterrupt:
        print("\n\n[*] 退出监测")


if __name__ == "__main__":
    main()
