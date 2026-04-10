# BLE 协议细节

## 概述

小米手环通过标准 BLE（Bluetooth Low Energy）GATT 协议提供心率数据。

## 关键 UUID

| UUID | 名称 | 用途 |
|------|------|------|
| 0x180D | Heart Rate Service | 心率服务声明 |
| 0x2A37 | Heart Rate Measurement | 心率测量特征（notify） |
| 0x2A38 | Body Sensor Location | 传感器位置（read） |

## 心率测量数据格式（0x2A37）

```
Byte 0: Flags
  Bit 0: Heart Rate Value Format (0 = UINT8, 1 = UINT16)
  Bit 1-2: Sensor Contact Status
    00 = Not supported
    01 = Not supported
    10 = Supported, not detected
    11 = Supported, detected
  Bit 3: Energy Expended Present
  Bit 4: RR-Interval Present
Byte 1: Heart Rate Value (UINT8) or Bytes 1-2 (UINT16)
[Optional] Energy Expended (UINT16, in kilo-joules)
[Optional] RR-Intervals (UINT16 each, in 1/1024 second units)
```

### 实际抓包数据

小米手环 9 Pro 实测数据：
```
00 59  → flags=0x00, HR=89 bpm (UINT8)
00 5a  → flags=0x00, HR=90 bpm (UINT8)
00 57  → flags=0x00, HR=87 bpm (UINT8)
00 58  → flags=0x00, HR=88 bpm (UINT8)
```

特点：
- 只使用 UINT8 格式（心率 < 255）
- 无 Energy Expended 字段
- 无 RR-Interval 字段
- 无 Sensor Contact Status

## 连接流程

```
1. 扫描 BLE 广播
   └─ 查找包含 0x180D 服务 UUID 的设备

2. 建立 GATT 连接
   └─ 连接超时 15 秒

3. 服务发现（枚举所有服务和特征）
   └─ 确认 0x2A37 特征存在且支持 notify

4. 订阅通知
   └─ Client Characteristic Configuration Descriptor (CCCD)
   └─ 写入 0x0100 启用通知

5. 接收心率数据
   └─ 每秒约 1 次推送

6. 断开连接
   └─ 写入 0x0000 禁用通知
```

## 小米手环 BLE 特征

### 广播数据

小米手环 9 Pro 的广播包含：

1. **厂商数据** (Manufacturer Data)
   - Manufacturer ID: 0x038f（小米）
   - 内容包含 "Xiaomi Smart Band 9 Pro" ASCII 字符串

2. **服务 UUID**
   - 正常模式：0xFDA5, 0xFE95, 0xFC66（小米私有服务）
   - 心率广播模式：额外广播 0x180D（标准心率服务）

### 心率广播模式

当手环开启"心率广播"设置后：
- 广播包中会增加 0x180D 服务 UUID
- 此时可通过 GATT 连接读取心率
- 如果手机同时连接手环，0x180D 可能不出现（BLE 单连接限制）

### 服务枚举结果（实测）

```
SERVICE 0000180d-... | Heart Rate
  - 00002a37-... | notify        ← 心率数据
  - 00002a38-... | read          ← 传感器位置

SERVICE 0000180f-... | Battery Service
  - 00002a19-... | notify, read  ← 电量

SERVICE 0000180a-... | Device Information
  - 00002a50-... | read          ← PnP ID

SERVICE 0000fe95-... | Xiaomi Mi Service
SERVICE 0000fdaa-... | Xiaomi Unknown
SERVICE 0000fc66-... | Xiaomi Unknown
... (其他小米私有服务)
```

## macOS 特殊注意事项

### 地址格式
macOS CoreBluetooth 使用 UUID 格式的地址（如 `4DA3A813-...`），而非传统 MAC 地址。每次扫描地址可能变化，**不要缓存地址用于重连**。

### 权限
- macOS 12+ 需要蓝牙权限
- 首次运行 Python BLE 代码会弹出权限对话框
- 如未授予权限，会抛出 `PermissionError`
- 设置路径：系统设置 > 隐私与安全性 > 蓝牙

### 连接稳定性
- macOS BLE 栈在某些情况下不稳定
- 建议使用 bleak 的 `BleakClient` 上下文管理器确保正确断开
- 断线后自动重连是必要的

## bleak 库版本

本项目基于 bleak 3.x 开发和测试：

```python
import bleak
# bleak.__version__  # "0.22.x" or later
```

安装：
```bash
pip install "bleak>=0.22.0"
```
