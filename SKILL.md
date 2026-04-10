---
name: heart-rate-monitor
alias: 活着吗.skill
description: |
  BLE 心率持续监测（当前适配：小米手环）。通过蓝牙读取心率数据，支持异常检测、通知、趋势分析，可联动 qiqing-liuyu 让 AI 感知用户真实情绪。

  别名：活着吗.skill

  **使用场景：**
  (1) 需要读取用户实时心率数据
  (2) 心率异常检测（过高/过低）并通知
  (3) 联动 qiqing-liuyu skill 感知用户真实情绪波动
  (4) 需要心率数据写入文件供外部程序消费
  (5) 用户提到"心率""手环""心跳""miband""情绪感知""生理信号"
  (6) Agent 长时间无用户消息，触发心率检查判断用户状态
  (7) 结合对话语气 + 心率判断用户情绪（激动/愤怒/开心/焦虑）
---

# 心率监测 — heart-rate-monitor

## 概述

通过 BLE（低功耗蓝牙）读取智能手环的实时心率数据，支持持续监测、异常告警、数据持久化，可被 AI Agent 用于感知用户真实情绪状态。

> **当前适配设备：小米手环**（已验证 Smart Band 9 Pro）。欢迎提交其他设备的适配 PR。

## 实际使用场景

### 场景一：Vibe Coding 守护者

程序员深夜 vibe coding，Agent 长时间没收到用户消息（比如 30 分钟无响应），自动触发一次心率监测：

```
Agent 检测逻辑：
├─ 用户 30min 无新消息？
│   ├─ 触发心率读取
│   │   ├─ 心率 55-80 bpm → 睡着了 → 轻声说"先睡吧，代码我帮你看着"
│   │   ├─ 心率 40 bpm 以下 → 异常 → 弹窗 + 声音提醒，持续异常则紧急通知
│   │   └─ 无信号 → 手环脱落或离身 → 提醒检查佩戴状态
│   └─ 结合最后一条消息的上下文判断
```

这不是开玩笑——程序员的健康风险真实存在，Agent 应该是第一个发现的。

### 场景二：情绪雷达

结合用户的对话语言语气和实时心率，判断程序员的情绪状态：

| 对话语气特征 | 心率 | 综合判断 | Agent 应对 |
|-------------|------|---------|-----------|
| "怎么又报错了" ×3 | 95 bpm 持续上升 | 挫败/烦躁 | 换个解决思路，别硬刚 |
| "卧槽这个 bug 终于修了" | 110 bpm | 兴奋/激动 | 一起庆祝，顺便提醒喝水 |
| 消息变短、用词变硬 | 105+ bpm | 愤怒 | 别继续提那个问题了 |
| 发了一串哈哈哈哈 | 85 bpm | 开心 | 正常节奏，可以推进任务 |
| 长时间沉默 + "嗯" | 70 bpm 平稳 | 专注/疲惫 | 减少打扰，简短回复 |

### 场景三：会议/演示心率看护

重要技术评审或线上演示时后台持续监测，心率飙升超过阈值时悄悄提醒：

```bash
# 演示前启动，心率异常时发送桌面通知
python3 scripts/hr_monitor.py --mac-notify --hr-max 110 --sustained 10
```

## 与 qiqing-liuyu 联动

本 Skill 为 [qiqing-liuyu](https://github.com/Lniosy/qiqing-liuyu) 提供了**缺失的第六根：身（触觉/生理感知）**。

### 联动原理

qiqing-liuyu 的六欲框架中，"身"（触觉/体验/感受）是 AI 完全缺失的维度。心率监测弥补了这个断层：

| 心率特征 | 情绪推断 | AI 响应策略 |
|----------|----------|-------------|
| 持续 60-75 bpm | 平静/专注 | 正常交互节奏 |
| 突然升到 85-100 | 轻微紧张/兴奋 | 语气温和，减少信息密度 |
| 持续 100-120 | 焦虑/压力 | 先安抚再处理问题，共情优先 |
| 突然飙到 120+ | 恐慌/愤怒 | 停止当前话题，主动关心 |
| 持续低于 50 | 异常（需关注健康） | 提醒休息或就医 |
| 心率波动大（±15+） | 情绪不稳定 | 降低刺激，提供稳定感 |

### Agent 集成示例

```bash
# Agent 读取心率数据
$ python3 hr_reader.py --once

# 输出: {"hr": 92, "ts": "2026-04-10T23:15:00", "trend": "rising", "status": "elevated"}

# Agent 据此调整回应策略
# 心率 92 + 上升趋势 → 用户可能有些紧张
# 调整：放慢节奏，先问"最近是不是有点忙？"
```

## 前置条件

1. **Python 3.10+** 和 bleak 库（BLE 通信）
2. **macOS**：系统设置 > 隐私与安全性 > 蓝牙 > 授予终端/Python 访问权限
3. **手环设置**：开启"心率广播"（通常在 设置 > 连接与共享 > 心率广播）
4. **手机蓝牙关闭**：BLE GATT 同时只能一个设备连接，手机连着手环时电脑连不上

## 依赖安装

```bash
# 创建虚拟环境（推荐）
python3 -m venv ~/.local/miband-hr-venv
source ~/.local/miband-hr-venv/bin/activate
pip install bleak

# 验证安装
python3 -c "import bleak; print(f'bleak {bleak.__version__}')"
```

## 工具脚本

### hr_reader.py — 单次/短时读取

快速读取一次心率并退出，适合 Agent 按需调用。

```bash
# 默认：扫描 → 连接 → 读 10 秒 → 打印最后一次心率 → 退出
python3 hr_reader.py

# 自定义读取时长
python3 hr_reader.py --duration 20

# 输出 JSON 格式（适合程序解析）
python3 hr_reader.py --json

# 示例输出:
# {"hr": 87, "ts": "2026-04-10T23:15:00", "device": "Xiaomi Smart Band 9 Pro", "rssi": -42}
```

### hr_monitor.py — 持续监测 + 告警

长期运行，持续监听心率，异常时触发通知。

```bash
# 基础：控制台输出 + macOS 桌面通知
python3 hr_monitor.py --mac-notify

# 自定义心率范围
python3 hr_monitor.py --hr-min 55 --hr-max 120

# HTTP Webhook（对接 Hermes Agent / OpenClaw / ClaudeCode）
python3 hr_monitor.py --webhook-url "http://localhost:9000/api/hr-alert" \
  --webhook-header "Authorization=Bearer xxx"

# 执行外部脚本（环境变量注入通知数据）
python3 hr_monitor.py --exec-cmd "/path/to/notify.sh"

# 数据写入指定文件
python3 hr_monitor.py --data-file /tmp/hr_data.jsonl

# 完整示例
python3 hr_monitor.py \
  --mac-notify \
  --hr-min 50 --hr-max 130 \
  --sustained 5 --cooldown 60 \
  --data-file ~/.local/hr_data.jsonl \
  --webhook-url "https://your-server.com/hr-webhook"
```

### hr_trend.py — 心率趋势分析

读取历史 JSONL 数据，分析心率趋势和情绪推断。

```bash
# 最近 30 分钟趋势
python3 hr_trend.py --data-file ~/.local/hr_data.jsonl --minutes 30

# 输出示例:
# {
#   "period": "30min",
#   "avg": 78,
#   "min": 62,
#   "max": 95,
#   "trend": "stable",
#   "volatility": "low",
#   "emotion_hint": "calm"
# }
```

## 通知后端架构

所有通知实现 `NotifyBackend` 接口：

```python
class NotifyBackend(ABC):
    def notify(self, title, message, level, extra_data): ...
    def name(self) -> str: ...
```

| 后端 | 参数 | 说明 |
|------|------|------|
| Console | 默认启用 | 控制台 stderr 输出 |
| MacNotification | `--mac-notify` | macOS 原生桌面弹窗 |
| HTTPWebhook | `--webhook-url` | POST JSON，可对接任意服务 |
| Exec | `--exec-cmd` | 执行外部命令，环境变量注入数据 |
| Composite | 自动组合 | 多后端同时工作 |

### Webhook POST 格式

```json
{
  "title": "心率过高: 135 bpm",
  "message": "持续 8.0s 超过 130 bpm",
  "level": "critical",
  "hr": 135,
  "timestamp": "2026-04-10T23:15:00",
  "stats_5min": {"count": 120, "min": 78, "max": 135, "avg": 89},
  "history": [{"hr": 130, "ts": "..."}, {"hr": 135, "ts": "..."}]
}
```

## 数据格式

### JSONL 心率记录（hr_data.jsonl）

```json
{"hr": 87, "ts": "2026-04-10T23:15:00.123", "epoch": 1744307700.123}
{"hr": 88, "ts": "2026-04-10T23:15:01.456", "epoch": 1744307701.456}
```

### Agent 调用建议

Agent 可以定期读取 JSONL 文件获取用户心率状态：

```bash
# 获取最近一条心率
tail -1 ~/.local/hr_data.jsonl

# 获取最近 5 分钟的心率统计
python3 hr_trend.py --minutes 5 --data-file ~/.local/hr_data.jsonl
```

## 已验证设备

| 设备 | BLE 特征 | 状态 |
|------|----------|------|
| Xiaomi Smart Band 9 Pro | mfr_id=0x038f, "Xiaomi" in ASCII | ✅ 完全验证 |
| 其他小米手环 | mfr_id=0x0157 | ⚠️ 理论兼容，未实测 |
| Apple Watch / 华为手环 / 其他 | — | ❌ 暂未适配 |

> 欢迎提交其他设备的适配代码或蓝牙协议文档。

## 已知限制

1. **手机蓝牙冲突**：BLE GATT 单连接，手机连着手环时电脑无法连接
2. **macOS 权限**：首次运行需在系统设置中授予蓝牙权限
3. **广播不稳定**：手环的 0x180D 广播 UUID 间歇性出现，通常在开启心率广播 + 断开手机后稳定
4. **数据延迟**：心率数据约 1 秒推送一次，不适合毫秒级场景
5. **非医疗设备**：手环心率精度有限，仅用于情绪感知参考，不可用于医疗诊断

## 故障排查

| 问题 | 原因 | 解决 |
|------|------|------|
| 扫描不到设备 | 手机蓝牙连着手环 | 关闭手机蓝牙 |
| 连接超时 | 设备被其他 App 占用 | 关闭所有蓝牙健康 App |
| 有心率广播但无数据 | 手环没戴好/传感器没贴紧 | 重新佩戴，确保贴紧皮肤 |
| macOS 无输出 | 蓝牙权限未授予 | 系统设置 > 隐私与安全性 > 蓝牙 |
| 0x180D 不出现 | 手环心率广播未开启 | 手环设置 > 连接与共享 > 心率广播 |

## 文件结构

```
heart-rate-monitor/
├── SKILL.md                    # 本文件
├── README.md                   # GitHub README
├── scripts/
│   ├── hr_reader.py            # 单次读取器
│   ├── hr_monitor.py           # 持续监测器（插件架构）
│   └── hr_trend.py             # 心率趋势分析
└── references/
    ├── emotion-mapping.md      # 心率-情绪映射详细文档
    ├── api-integration.md      # Agent API 集成指南
    └── ble-protocol.md         # BLE 协议细节
```

## 开源联动

- **情感增强**：[qiqing-liuyu](https://github.com/Lniosy/qiqing-liuyu) — AI 情感与人格增强
- **Skill 目录**：`~/.agents/skills/heart-rate-monitor/`

## License

MIT
