# AutoBench

面向产线/实验室的串口测试自动化上位机。通过串口与被测设备（DUT）通信，控制 Keysight 34970A 数字万用表、IT6382 程控电源与 Relayboard 继电器板，按测试序列自动执行测量与判定，实时显示 Pass/Fail，生成 CSV 报表，可选把结果上报 SFC 系统。

| 项目 | 内容 |
|---|---|
| 界面 | PySide6 + PySide6-Fluent-Widgets（Fluent 风格） |
| 运行环境 | Windows 10/11，Python 3.12+ |
| 入口 | `python main.py` |
| 测试模式 | 手动单通道 / DUT 插拔自动 / 多通道并行（1–8） |
| 版本 | `1.0.1` |
| 许可 | [Apache License 2.0](LICENSE) |

## 目录

1. [简介](#1-简介)
2. [特性](#2-特性)
3. [环境要求](#3-环境要求)
4. [快速开始](#4-快速开始)
5. [使用说明](#5-使用说明)
6. [配置系统](#6-配置系统)
7. [项目结构](#7-项目结构)
8. [架构设计](#8-架构设计)
9. [仪器支持](#9-仪器支持)
10. [打包发布](#10-打包发布)
11. [维护](#11-维护)
12. [许可](#12-许可)

## 1. 简介

AutoBench 把测试逻辑与执行代码分离：测试序列（`Main.csv`）、判据（`Limits.csv`）和测量参数全部由配置定义，增删测试项只改表、不改代码。同一套测试引擎以模板方法复用于单通道与最多 8 通道并行测试，每颗 DUT 的每步测量值、判定结果与耗时都会落盘，便于回溯。

**设计取向：**

- **数据驱动** — 测试项与判据由双 CSV 定义，仓库内只保留示例结构
- **一套引擎两种模式** — `BaseTestRunner` 提供算法骨架，`TestRunner` / `ChannelRunner` 只实现钩子
- **可回放** — 单颗 DUT 一份日志目录 + 日聚合 CSV 报表

## 2. 特性

- **双测试模式** — 手动输入 SN 点 Start；自动模式监控 DUT 串口插拔即测
- **多通道并行测试** — 最多 8 个通道同时测试独立 DUT，每通道独立串口（当前阶段多通道暂不使用仪器）
- **双 CSV 架构** — `Main.csv`（测试序列）+ `Limits.csv`（判据），按 SubTestName 合并
- **5 通用测量方法** — `Read_ASCII_CMD`、`Read_HEX_CMD`、`Read_IMPEDANCE`、`Read_VOLTAGE`，以及反射调用的自定义方法
- **Config 驱动测试** — 测试步骤完全由 CSV 的 config 列定义，新增测试项无需写代码
- **Config 新旧兼容** — 同时支持 `('key':'val')` 旧格式与 `hex_cmd <指令>` 空格分隔新格式
- **Pass/Fail 判定链** — No Empty → EQUAL → PASSED → 数值比较 → hex 精确匹配 → 空 limit
- **Visible 控制** — `Limits.csv` 中 `Visible=N` 的项后台静默判定，界面不显示上下限
- **Tab 分页布局** — 单通道：测试信息 | Log；多通道：Summary + 各通道独立 Tab
- **Fail 行为可配置** — 「Fail 时继续测试」开关：开 = 失败继续，关 = 失败即停
- **SFC 上报** — 在线模式下 connect → check_route → upload_result（OK/NG）
- **Fluent 设置页** — 按大类折叠分组，点开编辑细项，密码 `123` 解锁编辑

## 3. 环境要求

- Windows 10/11
- Python 3.12+
- [uv](https://docs.astral.sh/uv/)（推荐）或 pip
- NI-VISA（GPIB 仪器需要；USB 模式可选）
- FTDI USB 转串口驱动（34970A 以 USB 连接时需要）

## 4. 快速开始

### 4.1 安装

```bash
uv sync
```

不使用 uv 时：

```bash
pip install -r requirements.txt
```

### 4.2 启动

```bash
uv run main.py
```

### 4.3 首次运行

1. 连接仪器后**重启软件**，等待自动检测完成
2. 顶栏状态圆点变绿表示就绪：●34970A ●IT6382 ●Relay ●DUT
3. 输入 SN → 点 **Start** 或按回车开始测试

配置文件写入 `%APPDATA%\AutoBench\`（如 `C:\Users\<user>\AppData\Roaming\AutoBench\`），首次运行自动创建。

## 5. 使用说明

### 5.1 手动测试

1. 确认仪器已连接（顶栏圆点为绿色）
2. 输入 SN
3. 点 **Start** 或按 Enter
4. 结果实时写入表格，完成后生成 CSV 报表

### 5.2 自动测试

1. 设置页 → 串口设置 → 填入 DUT Location path（如 `1-3.4`）；留空则按 Hub 下游端口号自动映射 Slot
2. 复合设备若同时暴露 `MI_00` / `MI_02`，在「DUT 串口接口」选择实际测试口（如 `MI_02`）
3. 打开「自动测试模式」开关
4. 插入 DUT → 自动开始测试；测试中拔出 → 立即中止并判定 Fail，后续测试项跳过；重新插入 → 再次自动测试

### 5.3 多通道测试

1. **配置**：设置页 → 多通道设置 → 开启「多通道测试模式」→ 选择通道数量（1–8）→ 展开「通道配置」分组，为每个通道勾选「是否测试」并填写 Location path（留空则按 Hub 端口尾号）→ 保存（通道配置变更需重启）
2. **测试**：插入 DUT 后按 Slot 自动触发；也可在主页各通道卡片内输入 SN 后点 **全局 Start**。点 Start 不要求先连好仪器或配好串口，缺失的部分会在对应通道的 Log 中按测试项报错
3. **拔出处理**：测试中拔出立即中止，判定 Fail，并按正常 Fail 统计
4. **汇总**：Summary Tab 的通道卡片显示 SN、状态与 Input / Pass / Fail 计数（多次 Start 连续累计）；卡片背景按状态着色（测试中黄、PASS 绿、FAIL 红），未勾选通道显示「不测试」

> 当前阶段多通道测试不使用仪器。

### 5.4 设置页

点击顶栏「设置」按钮进入，输入密码 `123` 解锁编辑。页面按大类折叠，顺序为：通用设置、串口设置、多通道设置、SFC 设置、仪器设置，点击大类标题展开细项，再次点击收起。

设置页 → 串口设置 →「可用 DUT 设备」可查询 VID/PID 匹配的串口，列出 `COMx` 与对应 `Location path`（如 `1-3.4`），直接复制填入通道配置。

## 6. 配置系统

### 6.1 Main.csv — 测试序列

| 列 | 说明 |
|---|---|
| `TestName` | 测试分组名（如 `DUTInfo`、`VoltageCheck_OVP`） |
| `Function` | 方法名（`Read_ASCII_CMD` / `Read_HEX_CMD` / `Read_IMPEDANCE` / `Read_VOLTAGE` / 自定义方法） |
| `SubTestName` | 表格显示名，关联 `Limits.csv` 的 key |
| `Running` | `Y` = 加入测试序列，`N` = 跳过 |
| `config` | 驱动参数（见 6.3）。仓库内 `hex_cmd` 均为空，需按被测产品填写 |

### 6.2 Limits.csv — 判据

| 列 | 说明 |
|---|---|
| `SubTestName` | 关联 `Main.csv` 同名字段 |
| `LowerLimit` / `UpperLimit` | 判定范围（数值 / `PASSED` / `No Empty` / `EQUAL` / 空 = 有值即 Pass） |
| `Unit` | 单位（`Ω` / `mV` / 空） |
| `Visible` | `Y` = 界面显示上下限列，`N` = 后台静默判定 |

加载时 `limits_loader.py` 按 SubTestName 合并两张表，生成 `TestPlan`。

### 6.3 config 列格式

支持两种格式，自动识别：

```python
# 旧格式 — dict/paren 风格
('hex_cmd':'<HEX 指令>')
('hex_cmd':'<HEX 指令>', 'regex':'hw_id\\s\\W\\s(\\w+)', 'group':'1', 'delay':'1')

# 新格式 — 空格分隔（Atlas2 风格）
hex_cmd <HEX 指令>
hex_cmd <HEX 指令> hw_id\s\W\s(\w+) 1 1

# 特殊 action
connect                    # 连接 DUT
method Check_USB_Ready     # 反射调用 TestItem 方法
```

| 字段 | 说明 |
|---|---|
| `hex_cmd` | 要发送的 hex 指令字符串 |
| `cmd` / `command` | ASCII 命令 |
| `regex` | 正则表达式提取值 |
| `group` | 正则捕获组编号（默认 1） |
| `delay` | 指令间延时（秒，默认 0.05–0.1） |
| `contains` | 检查返回值是否包含指定文本 |
| `pass_value` / `fail_value` | contains 模式的通过/失败值 |
| `set_attr` | 执行后设置 TestItem 属性（如 `MLBSN`、`FGSN`） |
| `pre_cmds` / `post_cmds` | 前置/后置命令 |

### 6.4 测量方法

| Function | 用途 | 返回 | config 关键字段 |
|---|---|---|---|
| `Read_ASCII_CMD` | hex 指令 → ASCII 解码 → 正则提取值 | (raw_hex, ascii_str, value) | `hex_cmd`, `regex`, `group`, `set_attr` |
| `Read_HEX_CMD` | hex 指令 → 原始 hex 返回值（不做 ASCII 解码） | (raw_hex, ascii_str, hex_value) | `hex_cmd`, `contains`, `regex` |
| `Read_IMPEDANCE` | DMM 直读阻抗 | ("", str(Ω), float) | `channel`（101–217） |
| `Read_VOLTAGE` | DMM 直读电压（mV） | ("", str(mV), float) | `channel`（101–217） |
| 自定义方法 | 反射调用 TestItem 方法 | 方法返回值 | 无 config 或 `action: "method"` |

### 6.5 Pass/Fail 判定链

`TestConfig.evaluate(value)` 按优先级依次尝试：

| 优先级 | 条件 | 逻辑 |
|---|---|---|
| 1 | LowerLimit ∈ {`No Empty`, `Empty`} | `bool(value)` |
| 2 | LowerLimit 或 UpperLimit = `EQUAL` | 字符串精确匹配（忽略大小写） |
| 3 | LowerLimit 或 UpperLimit = `PASSED` / `ON` / `True` | 检查失败标志（FAILED / Error / None / False） |
| 4 | 上下限可转 float | `lo ≤ val ≤ hi` 数值比较 |
| 5 | 非数值非特殊字符串 | hex / 字符串精确匹配 |
| 6 | 空 limit | value 非 None 即 Pass |

### 6.6 系统配置

`%APPDATA%\AutoBench\` 下的三个 JSON：

| 文件 | 说明 |
|---|---|
| `system_config.json` | 系统配置（单套扁平配置） |
| `instrument_config.json` | 仪器连接配置（全局共享） |
| `channel_config.json` | 多通道 `location_ids` / `channels_enabled` |

`system_config.json` 常用键：

| 键 | 默认值 | 说明 |
|---|---|---|
| `log_path` | `~/Documents/AutoBench` | 数据根目录：日志写入 `unit-archive/`，CSV 写入 `Test_CSV/` |
| `log_retention_days` | 90 | 日志保留天数，过期自动删除 |
| `dut_baud_rate` | 921600 | DUT 串口波特率 |
| `dut_location_id` | `""` | DUT Location path（单通道模式） |
| `dut_interface` | `""` | 复合设备串口接口，如 `MI_02`；空 = 任意 |
| `dut_vid` / `dut_pid` | `""` | DUT VID/PID 过滤，如 `290B` / `092F` |
| `auto_test_mode` | false | 自动测试模式，监控 DUT 插拔即测 |
| `auto_connect_instruments` | true | 启动时自动检测并连接仪器；关闭后需手动连接 |
| `fail_stop_test` | true | 测试项失败后停止后续测试 |
| `auto_scroll_log` | true | 日志面板自动滚动 |
| `sfc_url` | `""` | SFC 服务器 URL |
| `sfc_online` | false | 是否启用 SFC 在线上报 |
| `sfc_vip` | `""` | SFC 终端 IP 地址 |
| `multi_channel_mode` | false | 启用多通道测试模式 |
| `channel_count` | 4 | 通道数量（1–8） |
| `channel_test_enabled` | `[true,…]` | 每通道是否参与测试 |
| `channel_location_ids` | `["","","",""]` | 每通道的 DUT Location path |

旧版双平台配置（`platform_mode` + `profiles`）在读取时自动展平，优先取 Windows profile。

**生效方式：**

| 方式 | 设置项 |
|---|---|
| 保存后立即生效 | 自动测试模式、自动滚动日志、Fail 时继续测试、SFC URL / 在线模式 / VIP、数据保存路径、DUT Location path（单通道）、DUT 波特率、多通道测试模式开关、仪器端口（下次连接生效） |
| 需要重启软件 | 自动连接仪器、DUT 串口接口、DUT VID / PID、通道数量、多通道通道配置（Location path / 是否测试） |

保存时只有涉及「需要重启」的设置才会弹出重启确认，其余直接生效。

### 6.7 数据目录

默认根目录 `~/Documents/AutoBench`，可在设置页修改：

```text
<log_path>/
├── unit-archive/                    # 单颗 DUT 归档
│   └── <SN>/<YYYYMMDD_HHMMSS>/      # test.log + records.csv
└── Test_CSV/                        # 日聚合测试报表
    └── <YYYYMMDD>.csv
```

## 7. 项目结构

```text
AutoBench/
├── main.py                          # 入口
├── requirements.txt                 # pip 依赖
├── resources/
│   ├── Main.csv                     # 测试序列
│   ├── Limits.csv                   # 判据
│   └── Error_Code.csv               # 错误码映射
└── app/
    ├── application.py               # QApplication 启动
    ├── controllers/
    │   ├── base_runner.py           # 测试执行引擎基类（模板方法）
    │   ├── test_runner.py           # 单通道执行（SFC + CSV）
    │   ├── channel_runner.py        # 多通道执行（独立 DUT 串口）
    │   ├── instrument_manager.py    # 仪器管理器单例
    │   ├── dut_monitor.py           # DUT 插拔监控（Windows 工厂）
    │   ├── windows_monitor.py       # 串口轮询 + Hub 端口 Slot 映射
    │   └── log_controller.py        # loguru → Qt 信号桥接
    ├── models/
    │   ├── test_plan.py             # TestStep + TestPlan 数据模型
    │   ├── test_item.py             # 测试项门面
    │   ├── dut_communicator.py      # DUT 串口连接/断开/检查
    │   ├── instrument_accessor.py   # 仪器访问门面
    │   ├── measurement_engine.py    # 通用测量方法 + 正则值提取
    │   ├── test_config.py           # CSV 行解析 + Pass/Fail 判定
    │   ├── device.py                # DUT 串口 Device + USB 端口定位
    │   ├── sfc_connector.py         # SFC HTTP 上报
    │   └── instruments/
    │       ├── base.py              # BaseInstrument ABC
    │       ├── keysight_34970a.py   # 34970A DMM
    │       ├── ps_it6382.py         # IT6382 程控电源
    │       └── relay_board.py       # 继电器板（v0/v1）
    ├── views/
    │   ├── main_window.py           # 主窗口 + QStackedWidget
    │   ├── control_bar.py           # 顶栏（仪器状态/SN/Start/计时器/设置）
    │   ├── status_header.py         # 状态卡片（Pass/Fail 计数/状态）
    │   ├── test_table.py            # 测试结果表格
    │   ├── log_panel.py             # 实时日志面板
    │   ├── settings_dialog.py       # 设置对话框（5 分组）
    │   ├── channel_tab.py           # 多通道单通道 Tab
    │   ├── summary_tab.py           # 多通道汇总 Tab
    │   ├── animations.py            # 脉冲呼吸 / 淡入淡出
    │   └── theme.py                 # 主题（色彩/字体/QSS）
    └── utils/
        ├── config.py                # 系统配置读写
        ├── config_parser.py         # config 列解析（新旧格式兼容）
        ├── constants.py             # 全局常量
        ├── limits_loader.py         # 双 CSV 加载合并
        ├── logger.py                # 日志（单 pcs 归档 + 过期清理）
        ├── paths.py                 # 输出目录解析
        └── csv_handler.py           # 测试结果 CSV 生成
```

## 8. 架构设计

### 8.1 模块分层

```text
┌──────────────────────────────────────────────────────────┐
│  UI 层 (views/)                                           │
│  MainWindow → TestTable / LogPanel / ControlBar / ...    │
│  信号连接: signal_value → test_table.set_value()          │
├──────────────────────────────────────────────────────────┤
│  控制层 (controllers/)                                    │
│  TestRunner / ChannelRunner — QThread 子类               │
│  BaseTestRunner — 模板方法基类                            │
│  _run_one() 分发 + _evaluate_result() 判定 + 钩子发射     │
├──────────────────────────────────────────────────────────┤
│  领域层 (models/)                                         │
│  TestItem (门面) → DutCommunicator + InstrumentAccessor  │
│                   + MeasurementEngine + 专属测试方法       │
│  TestPlan / TestStep (数据模型)                           │
│  TestConfig (evaluate 判定链)                             │
├──────────────────────────────────────────────────────────┤
│  基础设施 (utils/ + models/instruments/)                   │
│  limits_loader / config_parser / logger / csv_handler     │
│  BaseInstrument → 34970A / IT6382 / Relayboard           │
└──────────────────────────────────────────────────────────┘
```

### 8.2 单通道执行链路

```text
用户在 UI 输入 SN → 点 Start
  → MainWindow._start_test()
    → TestRunner(signals connected to TestTable + LogPanel)
      → run()
        → load_test_configs(steps)        # 从 TestPlan 解析 TestConfig
        → for cfg in configs:
            → _run_one(method, config, display)
              ├─ Read_ASCII_CMD  → MeasurementEngine.Read_ASCII_CMD()
              ├─ Read_HEX_CMD    → MeasurementEngine.Read_HEX_CMD()
              ├─ Read_IMPEDANCE → MeasurementEngine.Read_IMPEDANCE()
              ├─ Read_VOLTAGE   → MeasurementEngine.Read_VOLTAGE()
              └─ 其他 → getattr(TestItem, method)()   # 反射调用
            → _evaluate_result(display, value, cfg)
              ├─ cfg.evaluate(value) 判定 Pass/Fail
              ├─ 确定 display_value（PASSED/FAILED 或原始值）
              └─ 发射 signals → UI 表格更新 + 行着色
        → CSV 报表生成 + SFC 上报
```

### 8.3 Value 列显示规则

| Limits 类型 | Value 列显示 |
|---|---|
| PASSED | `PASSED`（Pass）或 `FAILED`（Fail） |
| 有上下限数值/字符串 | 正则提取后的原始值 |
| 空 limits | 原始值 / `None` |

## 9. 仪器支持

| 仪器 | 连接 | 能力 |
|---|---|---|
| Keysight 34970A | USB 串口（FTDI，9600 baud）/ GPIB（NI-VISA） | 2 线电阻测量、直流电压测量、批量扫描（每批最多 10 通道） |
| IT6382 程控电源 | GPIB（NI-VISA）/ USB 串口（自动检测） | 3 路独立输出、电压/电流读取 |
| Relayboard | 串口直连，v0（19200 baud）/ v1（9600 baud + 校验） | 8 路独立控制、批量控制、电源保护自动断电 |

## 10. 打包发布

使用 PyInstaller 生成 Windows 可执行程序：

```powershell
pyinstaller --windowed --name AutoBench --add-data "resources;resources" main.py
```

输出 `dist/AutoBench.exe`，`resources` 目录需随程序一起分发。

## 11. 维护

- **修改测试项**：编辑 `resources/Main.csv` + `resources/Limits.csv`
- **新增测试项**：两张 CSV 各加一行，SubTestName 对应即可，无需改代码
- **修改仪器端口**：设置页中修改，或直接编辑 `%APPDATA%\AutoBench\instrument_config.json`
- **重置配置**：删除 `%APPDATA%\AutoBench\system_config.json`，重启即恢复默认
- **日志**：`<log_path>/unit-archive/<SN>/<时间戳>/test.log`
- **CSV 报表**：单颗 DUT 写入 `<log_path>/unit-archive/<SN>/<时间戳>/records.csv`；日聚合写入 `<log_path>/Test_CSV/<YYYYMMDD>.csv`，含 `Slot` 列（单通道为 1）与 `Test Pass/Fail Status`

## 12. 许可

[Apache License 2.0](LICENSE)
