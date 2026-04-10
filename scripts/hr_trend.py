#!/usr/bin/env python3
"""
心率趋势分析工具

读取 JSONL 心率历史数据，分析趋势和情绪推断
适合 Agent 调用获取用户近期情绪状态
"""
import json
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional


def load_data(data_file: str, minutes: float = 30.0) -> List[Dict]:
    """加载最近 N 分钟的心率数据"""
    cutoff = time.time() - minutes * 60
    entries = []
    try:
        with open(data_file, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    entry = json.loads(line)
                    if entry.get("epoch", 0) >= cutoff:
                        entries.append(entry)
                except json.JSONDecodeError:
                    continue
    except FileNotFoundError:
        return []
    return entries


def compute_stats(entries: List[Dict]) -> Dict[str, Any]:
    """计算心率统计"""
    if not entries:
        return {"count": 0, "min": None, "max": None, "avg": None}

    hrs = [e["hr"] for e in entries]
    return {
        "count": len(hrs),
        "min": min(hrs),
        "max": max(hrs),
        "avg": round(sum(hrs) / len(hrs), 1),
        "std": round((sum((h - sum(hrs) / len(hrs)) ** 2 for h in hrs) / len(hrs)) ** 0.5, 1)
             if len(hrs) > 1 else 0,
    }


def detect_trend(entries: List[Dict]) -> str:
    """检测心率趋势"""
    if len(entries) < 10:
        return "insufficient_data"

    # 按时间分成前后两半
    mid = len(entries) // 2
    first = [e["hr"] for e in entries[:mid]]
    second = [e["hr"] for e in entries[mid:]]

    avg_first = sum(first) / len(first)
    avg_second = sum(second) / len(second)
    diff = avg_second - avg_first

    if diff > 8:
        return "rising"
    elif diff > 3:
        return "slightly_rising"
    elif diff < -8:
        return "falling"
    elif diff < -3:
        return "slightly_falling"
    else:
        return "stable"


def detect_volatility(entries: List[Dict]) -> str:
    """检测心率波动性"""
    if len(entries) < 5:
        return "unknown"

    hrs = [e["hr"] for e in entries]
    # 用相邻差值的标准差衡量波动
    diffs = [abs(hrs[i + 1] - hrs[i]) for i in range(len(hrs) - 1)]
    avg_diff = sum(diffs) / len(diffs)

    if avg_diff < 2:
        return "very_low"
    elif avg_diff < 5:
        return "low"
    elif avg_diff < 10:
        return "medium"
    else:
        return "high"


def infer_emotion(hr_avg: float, trend: str, volatility: str) -> Dict[str, Any]:
    """基于心率数据推断情绪状态"""
    hints = []

    # 基础情绪推断
    if hr_avg < 50:
        primary = "abnormal_low"
        hints.append("心率异常偏低，可能需要注意健康")
    elif hr_avg <= 65:
        primary = "very_calm"
        hints.append("非常平静，适合深度工作或休息")
    elif hr_avg <= 80:
        primary = "calm"
        hints.append("状态平稳，可以正常交流")
    elif hr_avg <= 95:
        primary = "slightly_active"
        hints.append("有些活跃，可能有轻微的情绪波动")
    elif hr_avg <= 110:
        primary = "elevated"
        hints.append("心率偏高，可能处于紧张或兴奋状态")
    elif hr_avg <= 130:
        primary = "high"
        hints.append("心率较高，可能焦虑或有较强情绪波动")
    else:
        primary = "very_high"
        hints.append("心率很高，可能处于高度紧张或情绪激烈状态")

    # 趋势修正
    if trend in ("rising", "slightly_rising"):
        hints.append("心率上升趋势，情绪可能正在变化")
    elif trend in ("falling", "slightly_falling"):
        hints.append("心率下降趋势，可能在逐渐平静")

    # 波动性修正
    if volatility in ("high", "medium"):
        hints.append("心率波动较大，情绪可能不太稳定")

    # Agent 建议策略
    if primary in ("abnormal_low", "very_high"):
        strategy = "health_alert"
    elif primary in ("high", "elevated") or volatility in ("high",):
        strategy = "empathy_first"
    elif primary in ("calm", "very_calm"):
        strategy = "normal"
    else:
        strategy = "gentle"

    return {
        "primary": primary,
        "hints": hints,
        "agent_strategy": strategy,
        "confidence": "low" if len(entries := []) else "medium",
    }


def analyze(data_file: str, minutes: float = 30.0) -> Dict[str, Any]:
    """完整分析"""
    entries = load_data(data_file, minutes)

    if not entries:
        return {
            "period": f"{minutes}min",
            "count": 0,
            "error": "no_data",
            "message": f"最近 {minutes} 分钟无心率数据",
        }

    stats = compute_stats(entries)
    trend = detect_trend(entries)
    volatility = detect_volatility(entries)
    emotion = infer_emotion(stats["avg"], trend, volatility)

    return {
        "period": f"{minutes}min",
        **stats,
        "trend": trend,
        "volatility": volatility,
        "emotion": emotion,
        "first_ts": entries[0].get("ts", ""),
        "last_ts": entries[-1].get("ts", ""),
    }


def main():
    import argparse
    p = argparse.ArgumentParser(description="心率趋势分析")
    p.add_argument("--data-file", type=str, required=True, help="JSONL 心率数据文件")
    p.add_argument("--minutes", type=float, default=30.0, help="分析时间窗口（分钟），默认 30")
    p.add_argument("--json", action="store_true", dest="output_json", help="JSON 输出")
    args = p.parse_args()

    result = analyze(args.data_file, args.minutes)

    if args.output_json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"=== 心率趋势（最近 {args.minutes} 分钟）===")
        print(f"  数据量: {result.get('count', 0)} 条")
        if result.get("error"):
            print(f"  {result['message']}")
            return
        print(f"  平均: {result['avg']} bpm")
        print(f"  范围: {result['min']} - {result['max']} bpm")
        print(f"  趋势: {result['trend']}")
        print(f"  波动: {result['volatility']}")
        print(f"  情绪推断: {result['emotion']['primary']}")
        print(f"  Agent 策略: {result['emotion']['agent_strategy']}")
        for hint in result['emotion']['hints']:
            print(f"  · {hint}")


if __name__ == "__main__":
    main()
