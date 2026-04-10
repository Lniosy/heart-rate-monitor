# Heart Rate Monitor / 心率监测

> 通过 BLE 读取智能手环实时心率，支持持续监测、异常告警、AI Agent 情绪感知
>
> **当前适配：小米手环**（已验证 Smart Band 9 Pro）

[![Python](https://img.shields.io/badge/Python-3.10+-blue.svg)](https://python.org)
[![Platform](https://img.shields.io/badge/Platform-macOS-green.svg)]()
[![Device](https://img.shields.io/badge/Device-Xiaomi_Mi_Band-orange.svg)]()
[![License](https://img.shields.io/badge/License-MIT-yellow.svg)]()

## 功能

- 实时读取小米手环心率（BLE GATT 连接）
- 持续监测 + 断线自动重连
- 心率异常检测（自定义范围 + 持续时长 + 冷却时间）
- 插件化通知后端（macOS 桌面通知 / HTTP Webhook / 外部命令）
- 心率数据 JSONL 持久化，供外部程序读取
- 心率趋势分析 + 情绪推断

## 与 qiqing-liuyu 联动

本项目为 [qiqing-liuyu](https://github.com/Lniosy/qiqing-liuyu)（AI 情感与人格增强）提供**生理感知层**。

qiqing-liuyu 的"六欲"框架中，"身"（触觉/生理感知）是 AI 完全缺失的维度。心率监测填补了这个空白：

```
用户心率 → 情绪推断 → AI 调整回应策略
```

| 心率 | 情绪推断 | AI 响应 |
|------|----------|---------|
| 60-75 bpm | 平静 | 正常交互 |
| 85-100 bpm | 紧张/兴奋 | 放慢节奏 |
| 100-120 bpm | 焦虑 | 先安抚再处理 |
| 120+ bpm | 恐慌/愤怒 | 停止当前话题，主动关心 |

### Agent 集成

支持 OpenClaw / Hermes / ClaudeCode 等 AI Agent 框架：

```bash
# Agent 按需读取心率
python3 scripts/hr_reader.py --json
# → {"hr": 92, "ts": "...", "trend": "rising", "status": "elevated"}

# 持续监测 + Webhook 推送（Agent 被动接收）
python3 scripts/hr_monitor.py --webhook-url "http://agent:9000/hr"

# 分析心率趋势
python3 scripts/hr_trend.py --minutes 30
# → {"avg": 78, "trend": "stable", "emotion_hint": "calm"}
```

## 快速开始

### 1. 安装依赖

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install bleak
```

### 2. 手环设置

- 进入手环：设置 > 连接与共享 > 心率广播 > 开启
- 关闭手机蓝牙（BLE 单连接限制）

### 3. 运行

```bash
# 单次读取
python3 scripts/hr_reader.py

# 持续监测 + macOS 通知
python3 scripts/hr_monitor.py --mac-notify

# 自定义心率范围
python3 scripts/hr_monitor.py --hr-min 55 --hr-max 120
```

## 前置条件

- macOS（已验证），Linux 理论兼容
- Python 3.10+
- 系统蓝牙权限（macOS: 系统设置 > 隐私与安全性 > 蓝牙）
- 小米手环开启心率广播
- 手机蓝牙关闭

## 通知后端

| 后端 | 参数 | 用途 |
|------|------|------|
| Console | 默认 | 终端输出 |
| macOS | `--mac-notify` | 桌面弹窗 |
| Webhook | `--webhook-url URL` | POST JSON 到任意服务 |
| Exec | `--exec-cmd "cmd"` | 执行外部脚本 |

## 设备适配

| 设备 | 状态 |
|------|------|
| Xiaomi Smart Band 9 Pro | ✅ 已验证 |
| 其他小米手环 | ⚠️ 理论兼容 |
| Apple Watch / 华为手环 / 其他 | ❌ 暂未适配 |

欢迎提交其他设备的适配 PR。

## 项目结构

```
heart-rate-monitor/
├── SKILL.md                    # Skill 定义
├── README.md                   # 本文件
├── scripts/
│   ├── hr_reader.py            # 单次读取
│   ├── hr_monitor.py           # 持续监测
│   └── hr_trend.py             # 趋势分析
└── references/
    ├── emotion-mapping.md      # 心率-情绪映射
    ├── api-integration.md      # Agent API 集成
    └── ble-protocol.md         # BLE 协议细节
```

## 限制

- BLE GATT 单连接（手机连着手环时电脑无法连）
- 手环心率广播需手动开启
- 非医疗设备，仅用于情绪感知参考
- 当前仅适配小米手环

## License

MIT
