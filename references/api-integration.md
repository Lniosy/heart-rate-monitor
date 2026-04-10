# Agent API 集成指南

## 支持的 Agent 框架

本 Skill 可被以下 AI Agent 框架集成：

- **OpenClaw** / **ClawX** — 作为 OpenClaw workspace skill 直接加载
- **Hermes Agent** — 通过 skill 系统加载，调用 CLI 工具
- **Claude Code** — 通过 `claude` CLI 调用 Python 脚本
- **OpenAI Codex** — 类似 Claude Code，通过终端调用
- **任意支持 shell 命令的 Agent** — 直接调用 Python 脚本

## 集成方式

### 方式一：按需读取（推荐）

Agent 在需要感知用户情绪时，主动调用 hr_reader.py：

```bash
# 获取当前心率（JSON 输出）
source ~/.local/miband-hr-venv/bin/activate
python3 hr_reader.py --json --duration 5

# 输出示例:
# {"hr": 92, "avg": 89, "min": 85, "max": 95, "samples": 5,
#  "trend": "rising", "status": "elevated", "volatility": 8, "volatility_level": "medium",
#  "device": "Xiaomi Smart Band 9 Pro", "ts": "2026-04-10T23:15:00"}
```

Agent 根据 `status` 和 `trend` 调整回应策略。

### 方式二：后台持续监测 + Webhook

Agent 启动后台监测进程，心率异常时通过 Webhook 推送：

```bash
# 后台启动监测
nohup python3 hr_monitor.py \
  --hr-min 50 --hr-max 130 \
  --sustained 5 --cooldown 60 \
  --webhook-url "http://localhost:9000/api/hr-alert" \
  --data-file ~/.local/hr_data.jsonl \
  > /tmp/hr_monitor.log 2>&1 &
```

Agent 维护一个 HTTP 端点接收 Webhook。

### 方式三：文件轮询

Agent 定期读取 JSONL 数据文件：

```bash
# 获取最近一条心率
tail -1 ~/.local/hr_data.jsonl

# 分析趋势
python3 hr_trend.py --data-file ~/.local/hr_data.jsonl --minutes 30 --json
```

## 与 qiqing-liuyu 联动实现

### OpenClaw 集成

在 OpenClaw 的 `SOUL.md` 或人格配置中添加：

```markdown
## 生理感知

当需要判断用户情绪时，除了分析文字内容，还可以通过心率数据辅助判断：
- 调用 `hr_reader.py --json` 获取实时心率
- 调用 `hr_trend.py --data-file ~/.local/hr_data.jsonl` 获取趋势
- 参考 emotion-mapping.md 中的映射规则

心率感知弥补了"六欲"中"身"（触觉/生理）的缺失，
使 AI 能够更准确地感知用户真实情绪状态。
```

### Agent 决策流程

```
用户消息输入
    │
    ├── 文字情感分析（qiqing-liuyu）
    │
    ├── 心率数据读取（本 Skill）
    │       │
    │       ├── hr_reader.py → 实时状态
    │       └── hr_trend.py → 趋势分析
    │
    └── 综合判断
            │
            ├── 文字平静 + 心率正常 → normal 策略
            ├── 文字平静 + 心率偏高 → 可能隐瞒情绪，gentle 策略
            ├── 文字焦虑 + 心率正常 → 可能是习惯性表达，normal 策略
            └── 文字焦虑 + 心率偏高 → 确认焦虑，empathy_first 策略
```

### Claude Code 集成示例

在 CLAUDE.md 中添加：

```markdown
## 心率感知

当对话涉及用户情绪或压力时，可以读取心率数据辅助判断：
```bash
source ~/.local/miband-hr-venv/bin/activate && python3 ~/.openclaw/workspace/skills/xiaomi-miband-hr/scripts/hr_reader.py --json
```

根据输出的 status 和 trend 调整回应：
- normal/stable → 正常交流
- elevated/rising → 温和语气，减少压力
- high/very_high → 停止当前话题，主动关心
```

### Hermes Agent 集成

Hermes 可直接加载本 Skill，通过 skill_view 获取使用说明，然后调用终端工具。

## Webhook 接收端示例

```python
from http.server import HTTPServer, BaseHTTPRequestHandler
import json

class HRHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers.get('Content-Length', 0))
        body = json.loads(self.rfile.read(length))
        hr = body.get('hr')
        level = body.get('level')
        
        if level == 'critical':
            # 心率异常，触发 AI 响应
            print(f"[ALERT] 心率异常: {hr} bpm")

HTTPServer(('0.0.0.0', 9000), HRHandler).serve_forever()
```

## 环境变量（Exec 后端）

当使用 `--exec-cmd` 时，以下环境变量会注入到子进程：

| 变量 | 示例 | 说明 |
|------|------|------|
| `NOTIFY_TITLE` | 心率过高: 135 bpm | 通知标题 |
| `NOTIFY_MESSAGE` | 持续 8.0s 超过 130 bpm | 通知内容 |
| `NOTIFY_LEVEL` | critical | 通知级别 |
| `NOTIFY_HR` | 135 | 当前心率 |
| `NOTIFY_DATA` | {JSON} | 完整数据（JSON） |

示例脚本：

```bash
#!/bin/bash
# notify.sh - 简单的心率异常通知脚本
echo "[$(date)] $NOTIFY_TITLE: $NOTIFY_MESSAGE" >> ~/hr_alerts.log

# 可以调用其他工具
# curl -X POST "https://api.example.com/alert" -d "$NOTIFY_DATA"
```
