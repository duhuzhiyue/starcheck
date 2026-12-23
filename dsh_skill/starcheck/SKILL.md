---
name: starcheck
description: Use when the user asks about satellite status or telemetry anomalies, whether a satellite can continue imaging, which satellites have low battery/high temperature/radiation alarms, or wants a constellation inspection report. Runs the local StarCheck Python CLI over a telemetry CSV; never invents telemetry values.
---

# 星况巡检

这是一个卫星状态巡检 skill。它读取遥测 CSV，运行确定性规则，然后用中文解释异常并给出建议。

## 何时使用

- 用户问“今天哪颗卫星有问题 / 哪些卫星异常 / 巡检一下”
- 用户问“3 号星还能继续拍照吗 / 某颗星电量、温度、链路怎么样”
- 用户要一份“今日巡检日报 / 卫星状态报告”
- 用户提供了一份卫星遥测 CSV，想快速看异常

## 命令

在项目根目录运行（路径按实际项目位置调整）：

```powershell
python -m starcheck inspect --data data\telemetry_sample.csv
python -m starcheck ask "3号星还能继续拍照吗？" --data data\telemetry_sample.csv
python -m starcheck report --data data\telemetry_sample.csv --out output\daily_report.md
```

如果用户想生成随机演化的模拟遥测：

```powershell
python -m starcheck sim --satellites 12 --steps 30 --seed 42 --out output\sim_telemetry.csv
```

如果用户已经指定了其他 CSV 文件，把 `--data` 换成那个路径。不要自己编造卫星数据。

## 回答规则

1. 先运行命令，再回答；所有数字都引用命令输出。
2. 先给结论，再给原因和建议，控制在 1–3 句。
3. 规则输出里没有的卫星或指标，直接说“当前数据里没有”。
4. 用户要报告时，运行 `report` 命令，并告诉用户文件路径。
5. 用户要“还能不能拍”时，优先用 `can_take_photo` 的结果，不要只看温度或电量单项。

## 规则速查

- 电量 ≤30% 警告，≤20% 严重；拍摄要求电量 ≥30%
- 温度 ≥70℃ 警告，≥80℃ 严重；拍摄要求温度 ≤75℃
- 存储 ≥85% 警告，≥95% 严重；拍摄要求存储 ≤90%
- 辐射告警为严重，暂不建议新增拍摄
- 链路离线为警告；仍可拍摄，但数据先存星上
- 载荷故障为严重，不建议继续拍摄
