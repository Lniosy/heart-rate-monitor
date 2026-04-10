#!/usr/bin/env python3
"""
小米手环心率单次读取器（Agent 友好版）

快速扫描 → 连接 → 读取心率 → 输出 JSON → 退出
适合 AI Agent 按需调用获取用户心率状态
"""
import asyncio
import json
import sys
from datetime import datetime
from bleak import BleakScanner, BleakClient

HRS_UUID = "0000180d-0000-1000-8000-00805f9b34fb"
HRM_UUID = "00002a37-0000-1000-8000-00805f9b34fb"


async def read_once(duration: float = 10.0, output_json: bool = False):
    """扫描 → 连接 → 读心率 → 返回结果"""
    # 扫描
    target = None

    def on_detect(dev, adv):
        nonlocal target
        uuids = [str(u).lower() for u in (adv.service_uuids or [])]
        if HRS_UUID in uuids and target is None:
            target = dev

    scanner = BleakScanner(detection_callback=on_detect)
    await scanner.start()
    for _ in range(30):
        await asyncio.sleep(0.5)
        if target:
            break
    await scanner.stop()

    if not target:
        result = {"error": "no_device", "message": "未找到心率广播设备", "hr": None}
        if output_json:
            print(json.dumps(result, ensure_ascii=False))
        else:
            print(f"[-] {result['message']}")
        return result

    # 连接
    try:
        async with BleakClient(target, timeout=15.0) as client:
            if not client.is_connected:
                raise ConnectionError("连接失败")

            # 查找特征
            hr_char = None
            for svc in client.services:
                for c in svc.characteristics:
                    if str(c.uuid).lower() == HRM_UUID:
                        hr_char = c
                        break
                if hr_char:
                    break

            if not hr_char:
                result = {"error": "no_hr_char", "message": "未找到心率特征", "hr": None}
                if output_json:
                    print(json.dumps(result, ensure_ascii=False))
                else:
                    print(f"[-] {result['message']}")
                return result

            # 读取心率
            hr_values = []

            def on_hr(sender, data):
                if len(data) >= 2:
                    flags = data[0]
                    hr = data[1] | ((data[2] << 8) if (flags & 1) and len(data) >= 3 else 0)
                    hr_values.append(hr)

            await client.start_notify(HRM_UUID, on_hr)
            await asyncio.sleep(duration)
            await client.stop_notify(HRM_UUID)

            if not hr_values:
                result = {"error": "no_data", "message": "未收到心率数据", "hr": None}
                if output_json:
                    print(json.dumps(result, ensure_ascii=False))
                else:
                    print(f"[-] {result['message']}")
                return result

            # 统计
            last_hr = hr_values[-1]
            avg_hr = round(sum(hr_values) / len(hr_values), 1)
            min_hr = min(hr_values)
            max_hr = max(hr_values)

            # 趋势判断
            if len(hr_values) >= 5:
                first_half = hr_values[:len(hr_values) // 2]
                second_half = hr_values[len(hr_values) // 2:]
                avg_first = sum(first_half) / len(first_half)
                avg_second = sum(second_half) / len(second_half)
                diff = avg_second - avg_first
                if diff > 5:
                    trend = "rising"
                elif diff < -5:
                    trend = "falling"
                else:
                    trend = "stable"
            else:
                trend = "unknown"

            # 状态判断
            if last_hr < 50:
                status = "dangerous_low"
            elif last_hr < 60:
                status = "low"
            elif last_hr <= 100:
                status = "normal"
            elif last_hr <= 120:
                status = "elevated"
            elif last_hr <= 140:
                status = "high"
            else:
                status = "dangerous_high"

            # 波动性
            if len(hr_values) >= 3:
                volatility = max(hr_values) - min(hr_values)
                if volatility < 10:
                    vol_level = "low"
                elif volatility < 20:
                    vol_level = "medium"
                else:
                    vol_level = "high"
            else:
                volatility = 0
                vol_level = "unknown"

            result = {
                "hr": last_hr,
                "avg": avg_hr,
                "min": min_hr,
                "max": max_hr,
                "samples": len(hr_values),
                "trend": trend,
                "status": status,
                "volatility": volatility,
                "volatility_level": vol_level,
                "device": target.name or "Unknown",
                "ts": datetime.now().isoformat(),
            }

            if output_json:
                print(json.dumps(result, ensure_ascii=False))
            else:
                print(f"[HR] {last_hr} bpm | avg={avg_hr} | trend={trend} | status={status}")

            return result

    except Exception as e:
        result = {"error": type(e).__name__, "message": str(e), "hr": None}
        if output_json:
            print(json.dumps(result, ensure_ascii=False))
        else:
            print(f"[-] {result['message']}")
        return result


def main():
    import argparse
    p = argparse.ArgumentParser(description="小米手环心率单次读取")
    p.add_argument("--duration", type=float, default=10.0, help="读取时长（秒），默认 10")
    p.add_argument("--json", action="store_true", dest="output_json", help="JSON 输出")
    args = p.parse_args()
    asyncio.run(read_once(duration=args.duration, output_json=args.output_json))


if __name__ == "__main__":
    main()
