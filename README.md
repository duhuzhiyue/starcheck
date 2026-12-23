# StarCheck 星况巡检

一个用 Python 写的卫星状态巡检智能体：读取一份卫星遥测 CSV，用规则找出异常，用自然语言告诉你“哪颗星有问题、为什么、建议怎么办”，并生成巡检日报。

项目只使用 Python 标准库，不需要安装第三方包。提供 **Windows 桌面版** 和 **命令行版**，可选接入大模型做解释。

> 本项目最初用于天津大学《创新实践启蒙项目》课程实践，当前仓库是整理后的软件版本。

## 功能

- 读取卫星遥测 CSV：电量、温度、存储、辐射告警、链路、载荷、当前任务
- 6 类巡检规则：电量、温度、存储、辐射、链路、载荷
- 组合判断“现在还能不能继续拍照”，给出阻断原因和注意事项
- 自然语言问答：哪颗星有问题、3 号星怎么样、5 号星链路怎么样
- 自动生成 Markdown 巡检日报
- Windows 桌面版：状态卡片、卫星表格、对话区、一键生成日报
- 可参数化动态模拟器：卫星数量、电量/温度/存储、链路/辐射/载荷概率都可调，状态随机演化
- 可选大模型解释：没有 API Key 时自动使用离线规则回答
- 提供 DSH skill，可作为 DeepSeek Harness 的外层入口
- 14 项 unittest 功能测试

## 快速开始

### 1. 准备 Python

需要 **Python 3.10 及以上**。Windows 用户从 [python.org](https://www.python.org/downloads/) 安装时，记得勾选 **Add python.exe to PATH**。

验证：

```powershell
python --version
```

### 2. 下载项目

在 GitHub 页面点击 **Code → Download ZIP**，解压到任意文件夹；或者：

```powershell
git clone https://github.com/duhuzhiyue/starcheck.git
cd starcheck
```

### 3. 启动桌面版

双击：

```text
run_gui.bat
```

或者：

```powershell
python -m starcheck.gui
```

### 不想安装 Python？

到 [Releases](https://github.com/duhuzhiyue/starcheck/releases/latest) 下载 `StarCheck-Windows.zip`，解压后双击 `Start-StarCheck.bat` 即可使用。

桌面版包含：

- 左侧：选择 CSV、重新巡检、生成日报、使用大模型开关、快捷提问
- 顶部工具栏：模拟器设置、开始/暂停、单步、重置、导出 CSV
- 右侧上方：正常 / 警告 / 严重数量卡片
- 右侧中间：卫星状态表（双击一行可直接问“这颗星怎么样”）
- 右侧下方：对话区，可直接输入问题

### 4. 命令行版

```powershell
# 一键演示：巡检 + 两个追问 + 生成日报
python -m starcheck demo

# 批量巡检
python -m starcheck inspect

# 问一个问题
python -m starcheck ask "3号星还能继续拍照吗？"

# 多轮对话
python -m starcheck chat

# 生成日报
python -m starcheck report

# 动态模拟：12 颗卫星，走 30 步，固定种子 42
python -m starcheck sim --satellites 12 --steps 30 --seed 42 --out output\sim_telemetry.csv
```

## 可以问什么

- 今天哪颗星有问题？
- 3 号星还能继续拍照吗？
- 5 号星链路怎么样？
- 哪些星电量低？
- 6 号星存储怎么样？
- 生成今天的巡检报告

## 动态模拟器

`starcheck/simulator.py` 是一个离散时间星座模拟器：每个仿真步按光照、任务耗电、散热、存储、链路、辐射、载荷等规则随机更新。默认参数偏向正常状态：初始电量 35–95、温度 40–75、存储 20–85，链路/辐射/载荷事件概率较低，初始巡检大部分卫星为正常；需要更高异常率时可在设置里自行调高。

桌面版使用方法：点击顶部“模拟器设置”，设置卫星数量、随机种子、初始电量范围、充电/耗电、环境温度、散热系数、存储/下传、链路/辐射/载荷概率等；点“应用并开始”会立即按新参数重新生成并开始模拟；再用“开始模拟”/“暂停模拟”/“单步”/“重置”控制仿真；“导出 CSV”会把当前快照写到 `output/telemetry_export.csv`。

命令行：

```powershell
python -m starcheck sim --satellites 12 --steps 30 --seed 42 --out output\sim_telemetry.csv
```

`--seed 0` 表示每次随机；`--config sim.json` 可以传入完整的 `SimConfig` JSON 字段。同一个种子、同一组参数会得到相同的演化序列。

## 遥测数据格式

`data/telemetry_sample.csv` 第一行是字段名，一星一行：

```csv
sat_id,name,timestamp,battery_pct,temperature_c,storage_pct,radiation_alarm,link_status,payload_status,current_task
S1,遥感一号,2026-12-21 08:00:00,76,48,42,0,online,normal,待机
S2,遥感二号,2026-12-21 08:00:00,26,61,55,0,online,normal,遥感拍摄
```

字段说明：

| 字段 | 说明 |
|---|---|
| `sat_id` | 卫星编号，例如 S1 |
| `name` | 卫星名称 |
| `timestamp` | 遥测时间 |
| `battery_pct` | 电量百分比 |
| `temperature_c` | 温度，摄氏度 |
| `storage_pct` | 存储占用百分比 |
| `radiation_alarm` | 0/1 或 true/false |
| `link_status` | online / offline |
| `payload_status` | normal / fault |
| `current_task` | 当前任务 |

要换成自己的数据：编辑这个 CSV，或者另存一份，然后运行：

```powershell
python -m starcheck inspect --data data\your_telemetry.csv
```

## 巡检规则

阈值集中在 `starcheck/rules.py` 的 `THRESHOLDS` 中。

| 检查项 | 预警 | 严重 | 拍摄限制 |
|---|---:|---:|---|
| 电量 | ≤30% | ≤20% | 低于 30% 不建议拍 |
| 温度 | ≥70℃ | ≥80℃ | 高于 75℃ 不建议拍 |
| 存储 | ≥85% | ≥95% | 高于 90% 不建议拍 |
| 辐射 | — | 告警即严重 | 告警时暂不建议拍 |
| 链路 | 离线即警告 | — | 可拍，但数据先存星上 |
| 载荷 | — | 故障即严重 | 故障时不建议拍 |

“还能不能继续拍照”是组合判断：电量、温度、存储、辐射、载荷都满足条件才允许。链路离线不阻止拍摄，但会提醒“数据先存星上”。

## 可选：大模型解释

默认是离线规则模式。想启用大模型解释，设置环境变量后加 `--llm`：

```powershell
$env:STARCHECK_API_KEY = "你的 API Key"
python -m starcheck ask "3号星还能继续拍照吗？" --llm
```

也兼容 `DEEPSEEK_API_KEY`。默认接口是 DeepSeek 的 OpenAI 兼容接口：

- `STARCHECK_BASE_URL`：默认 `https://api.deepseek.com`
- `STARCHECK_MODEL`：默认 `deepseek-chat`

大模型只负责把规则结果解释成自然语言，所有数值和判断都来自规则引擎；没有 Key 或网络失败时会自动回退到离线回答。

桌面版里勾选“使用大模型解释”也可以启用同样的能力。

## DSH skill（可选）

`dsh_skill/starcheck/SKILL.md` 是给 DeepSeek Harness 用的 skill。把它复制到用户技能目录：

```text
C:\Users\<你的用户名>\.agents\skills\starcheck
```

重新打开 DeepSeek Harness 后，可以在对话里说“帮我巡检一下卫星状态”。不安装也不影响 Python 命令行和桌面版的使用。

## 项目结构

```text
starcheck/
  starcheck/
    models.py       数据结构
    loader.py       读取遥测 CSV
    rules.py        巡检规则 + 拍摄判断
    prompts.py      大模型提示词
    llm.py          可选 DeepSeek/OpenAI 兼容接口
    report.py       生成 Markdown 日报
    agent.py        智能体：意图路由 + 工具 + 回答
    cli.py          命令行入口
    gui.py          桌面版（Tkinter）
    simulator.py    可参数化星座模拟器
    paths.py        源码/打包 exe 的路径处理
  data/
    telemetry_sample.csv
  tests/
    test_starcheck.py
  examples/
    daily_report.md
  dsh_skill/
    starcheck/SKILL.md
  run_gui.py
  run_gui.bat
  requirements.txt
  README.md
```

## 运行测试

```powershell
python -m unittest discover -s tests -v
```

## 打包成 Windows exe（可选）

```powershell
pip install pyinstaller
pyinstaller --noconsole --onefile --name StarCheck --add-data "data;data" run_gui.py
```

生成的 exe 在 `dist\StarCheck.exe`。首次运行可能会被 Windows 安全提示拦截，属于未签名程序的正常现象。

## 常见问题

- **提示找不到 Python**：确认安装时勾选了 Add python.exe to PATH，或使用 Python 完整路径。
- **双击 `run_gui.bat` 没反应**：在终端里运行 `python -m starcheck.gui` 查看报错。
- **Linux 缺少 tkinter**：Ubuntu/Debian 执行 `sudo apt install python3-tk`。
- **想改阈值**：编辑 `starcheck/rules.py` 的 `THRESHOLDS`。
- **想接真实遥测**：按上面的 CSV 字段准备文件，用 `--data` 指定。

## 许可

MIT License。详见 `LICENSE`。
