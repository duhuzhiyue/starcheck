# -*- coding: utf-8 -*-
"""把巡检结果写成人能直接看的 Markdown 日报。"""
from datetime import datetime
from typing import List

from .models import SatelliteReport, SEVERITY_LABEL, SEVERITY_ORDER


def _count_by_status(reports: List[SatelliteReport]):
    counts = {"normal": 0, "warning": 0, "critical": 0}
    for r in reports:
        counts[r.status] += 1
    return counts


def build_markdown(reports: List[SatelliteReport], title="星况巡检日报") -> str:
    counts = _count_by_status(reports)
    lines = [
        f"# {title}",
        "",
        f"- 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}",
        f"- 卫星数量：{len(reports)}",
        f"- 状态汇总：正常 {counts['normal']} / 警告 {counts['warning']} / 严重 {counts['critical']}",
        "",
        "## 一、卫星总览",
        "",
        "| 卫星 | 状态 | 电量 | 温度 | 存储 | 辐射 | 链路 | 载荷 | 当前任务 |",
        "|---|---|---:|---:|---:|---|---|---|---|",
    ]
    for r in reports:
        s = r.sat
        rad = "告警" if s.radiation_alarm else "正常"
        lines.append(
            f"| {s.sat_id} {s.name} | {SEVERITY_LABEL[r.status]} | {s.battery_pct:g}% | "
            f"{s.temperature_c:g}℃ | {s.storage_pct:g}% | {rad} | {s.link_status} | "
            f"{s.payload_status} | {s.current_task} |"
        )

    lines += ["", "## 二、需要关注的问题", ""]
    abnormal = [r for r in reports if r.findings]
    abnormal.sort(key=lambda r: SEVERITY_ORDER[r.status], reverse=True)
    if not abnormal:
        lines.append("当前没有发现异常。")
    for r in abnormal:
        s = r.sat
        lines.append(f"### {s.sat_id} {s.name}（{SEVERITY_LABEL[r.status]}）")
        lines.append("")
        for f in r.findings:
            lines.append(f"- **{f.title}**：{f.detail}。建议：{f.suggestion}")
        photo = "可以拍摄" if r.can_photo else "不建议继续拍摄"
        if r.photo_blockers:
            photo += "（" + "；".join(r.photo_blockers) + "）"
        lines.append(f"- **拍摄判断**：{photo}。")
        if r.photo_notes:
            lines.append("- **注意**：" + "；".join(r.photo_notes) + "。")
        lines.append("")

    lines += ["## 三、处置优先级", ""]
    critical = [r for r in reports if r.status == "critical"]
    warning = [r for r in reports if r.status == "warning"]
    if critical:
        lines.append("**立即处理：** " + "、".join(f"{r.sat.sat_id} {r.sat.name}" for r in critical))
    if warning:
        lines.append("")
        lines.append("**今日安排：** " + "、".join(f"{r.sat.sat_id} {r.sat.name}" for r in warning))
    lines += [
        "",
        "---",
        "说明：本报告由“星况巡检”智能体生成；数值来自遥测输入，异常由规则引擎判断，"
        "大模型如启用只负责文字整理，不参与数值计算。",
        "",
    ]
    return "\n".join(lines)


def save_markdown(reports: List[SatelliteReport], path: str, title="星况巡检日报"):
    text = build_markdown(reports, title=title)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path
