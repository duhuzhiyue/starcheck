# -*- coding: utf-8 -*-
"""星况巡检智能体：规则工具 + 意图路由 + 可选大模型解释。"""
import json
import re
from typing import List, Optional, Tuple

from . import llm
from .models import Satellite, SatelliteReport, SEVERITY_LABEL, SEVERITY_ORDER
from .prompts import SYSTEM_PROMPT, build_user_prompt
from .rules import THRESHOLDS, inspect_satellite
from .report import build_markdown, _count_by_status


class StarCheckAgent:
    def __init__(self, satellites: List[Satellite], use_llm: bool = False):
        self.satellites = satellites
        self.use_llm = use_llm
        self.set_satellites(satellites)

    def set_satellites(self, satellites: List[Satellite]):
        """替换当前卫星快照并重新巡检（供动态模拟器调用）。"""
        self.satellites = satellites
        self.reports: List[SatelliteReport] = [inspect_satellite(s) for s in satellites]
        self._by_id = {s.sat_id.lower(): s for s in satellites}
        self._by_name = {s.name: s for s in satellites}

    # ---------- 查询工具 ----------
    def _find_satellite(self, text: str) -> Optional[Satellite]:
        m = re.search(r"S\d+", text, re.I)
        if m:
            sat = self._by_id.get(m.group(0).lower())
            if sat:
                return sat
        m = re.search(r"(\d+)\s*号", text)
        if m:
            sat = self._by_id.get(("s" + m.group(1)).lower())
            if sat:
                return sat
        for name, sat in self._by_name.items():
            if name and name in text:
                return sat
        return None

    @staticmethod
    def _find_metric(text: str) -> Optional[str]:
        if "电量" in text or "电池" in text:
            return "battery"
        if "温度" in text or "过热" in text or "发热" in text:
            return "temperature"
        if "辐射" in text:
            return "radiation"
        if "链路" in text or "通信" in text or "信号" in text:
            return "link"
        if "存储" in text:
            return "storage"
        if "载荷" in text:
            return "payload"
        if "任务" in text:
            return "task"
        return None

    def _route(self, question: str) -> Tuple[str, Optional[Satellite], Optional[str]]:
        q = question.strip()
        low = q.lower()
        if any(k in q for k in ["报告", "日报", "巡检单"]):
            return "report", None, None
        if any(k in q for k in ["帮助", "怎么用", "能问什么"]) or low == "help":
            return "help", None, None

        sat = self._find_satellite(q)
        metric = self._find_metric(q)
        photo_words = ["还能", "能不能", "可以", "继续", "拍照", "拍摄", "能拍", "再接任务"]
        if sat and any(k in q for k in photo_words):
            return "can_photo", sat, None
        if sat and metric:
            return "metric", sat, metric
        if sat:
            return "sat_detail", sat, None
        if any(k in q for k in ["哪颗", "哪些", "异常", "问题", "巡检", "概况", "汇总",
                                "整体", "总体", "情况"]):
            if metric:
                return "metric_all", None, metric
            return "inspect_all", None, None
        if metric:
            return "metric_all", None, metric
        return "fallback", None, None

    # ---------- 渲染离线回答 ----------
    @staticmethod
    def _finding_text(report: SatelliteReport) -> str:
        parts = []
        for f in report.findings:
            parts.append(f"{f.detail}；建议：{f.suggestion}")
        return "；".join(parts)

    def _inspect_all_text(self) -> str:
        counts = _count_by_status(self.reports)
        lines = [f"共 {len(self.reports)} 颗星：正常 {counts['normal']} / 警告 {counts['warning']} / 严重 {counts['critical']}。"]
        abnormal = [r for r in self.reports if r.findings]
        abnormal.sort(key=lambda r: SEVERITY_ORDER[r.status], reverse=True)
        if not abnormal:
            lines.append("当前没有发现异常。")
            return "\n".join(lines)
        lines.append("需要关注：")
        for r in abnormal:
            lines.append(f"- [{SEVERITY_LABEL[r.status]}] {r.sat.sat_id} {r.sat.name}：{self._finding_text(r)}")
        return "\n".join(lines)

    def _sat_detail_text(self, sat: Satellite) -> str:
        r = self._by_id_to_report(sat)
        s = r.sat
        lines = [
            f"{s.sat_id} {s.name}（{SEVERITY_LABEL[r.status]}）",
            f"电量 {s.battery_pct:g}% | 温度 {s.temperature_c:g}℃ | 存储 {s.storage_pct:g}% | "
            f"辐射 {'告警' if s.radiation_alarm else '正常'} | 链路 {s.link_status} | "
            f"载荷 {s.payload_status} | 当前任务 {s.current_task}",
        ]
        if r.findings:
            lines.append("发现问题：")
            for f in r.findings:
                lines.append(f"- {f.title}：{f.detail}；建议：{f.suggestion}")
        else:
            lines.append("未发现异常。")
        lines.append(self._photo_text(r))
        return "\n".join(lines)

    def _by_id_to_report(self, sat: Satellite) -> SatelliteReport:
        for r in self.reports:
            if r.sat.sat_id == sat.sat_id:
                return r
        return inspect_satellite(sat)

    def _photo_text(self, r: SatelliteReport) -> str:
        s = r.sat
        if r.can_photo:
            text = f"{s.sat_id} {s.name}：可以继续拍摄。"
        else:
            text = f"{s.sat_id} {s.name}：不建议继续拍照。原因：" + "；".join(r.photo_blockers) + "。"
        if r.can_photo and r.photo_blockers:
            text += " 原因：" + "；".join(r.photo_blockers) + "。"
        if r.photo_notes:
            text += " 注意：" + "；".join(r.photo_notes) + "。"
        if not r.can_photo:
            text += " 建议：暂停载荷、先处理上述问题，再评估是否恢复拍摄。"
        return text

    def _metric_text(self, sat: Satellite, metric: str) -> str:
        r = self._by_id_to_report(sat)
        s = r.sat
        if metric == "battery":
            return f"{s.sat_id} {s.name} 电量 {s.battery_pct:g}%（预警线 {THRESHOLDS['battery_warning']:g}%，严重线 {THRESHOLDS['battery_critical']:g}%）。"
        if metric == "temperature":
            return f"{s.sat_id} {s.name} 温度 {s.temperature_c:g}℃（预警线 {THRESHOLDS['temperature_warning']:g}℃，严重线 {THRESHOLDS['temperature_critical']:g}℃）。"
        if metric == "storage":
            return f"{s.sat_id} {s.name} 存储占用 {s.storage_pct:g}%（预警线 {THRESHOLDS['storage_warning']:g}%，严重线 {THRESHOLDS['storage_critical']:g}%）。"
        if metric == "radiation":
            return f"{s.sat_id} {s.name} 辐射状态：{'告警' if s.radiation_alarm else '正常'}。"
        if metric == "link":
            return f"{s.sat_id} {s.name} 链路状态：{s.link_status}。"
        if metric == "payload":
            return f"{s.sat_id} {s.name} 载荷状态：{s.payload_status}。"
        if metric == "task":
            return f"{s.sat_id} {s.name} 当前任务：{s.current_task}。"
        return "没有这个指标。"

    def _metric_all_text(self, metric: str) -> str:
        lines = []
        for r in self.reports:
            s = r.sat
            label = {"battery": "电量", "temperature": "温度", "storage": "存储",
                     "radiation": "辐射", "link": "链路", "payload": "载荷", "task": "任务"}[metric]
            if metric == "battery":
                value = f"{s.battery_pct:g}%"
            elif metric == "temperature":
                value = f"{s.temperature_c:g}℃"
            elif metric == "storage":
                value = f"{s.storage_pct:g}%"
            elif metric == "radiation":
                value = "告警" if s.radiation_alarm else "正常"
            elif metric == "link":
                value = s.link_status
            elif metric == "payload":
                value = s.payload_status
            else:
                value = s.current_task
            lines.append(f"- {s.sat_id} {s.name}：{label} {value}")
        return "各星" + {"battery": "电量", "temperature": "温度", "storage": "存储",
                          "radiation": "辐射", "link": "链路", "payload": "载荷", "task": "任务"}[metric] + "：\n" + "\n".join(lines)

    def _render_action(self, action: str, sat: Optional[Satellite], metric: Optional[str]) -> str:
        if action == "report":
            return build_markdown(self.reports)
        if action == "help":
            return ("可以这样问：\n"
                    "- 今天哪颗星有问题？\n"
                    "- 3 号星还能继续拍照吗？\n"
                    "- 5 号星链路怎么样？\n"
                    "- 哪些星电量低？\n"
                    "- 生成今天的巡检报告")
        if action == "inspect_all":
            return self._inspect_all_text()
        if action == "sat_detail" and sat:
            return self._sat_detail_text(sat)
        if action == "can_photo" and sat:
            return self._photo_text(self._by_id_to_report(sat))
        if action == "metric" and sat and metric:
            return self._metric_text(sat, metric)
        if action == "metric_all" and metric:
            return self._metric_all_text(metric)
        return ("我没太理解。可以试试：\n"
                "- 今天哪颗星有问题？\n"
                "- 3 号星还能继续拍照吗？\n"
                "- 5 号星链路怎么样？\n"
                "- 生成今天的巡检报告")

    # ---------- 对外接口 ----------
    def answer(self, question: str) -> str:
        action, sat, metric = self._route(question)
        offline = self._render_action(action, sat, metric)

        if (self.use_llm and action not in {"report", "help", "fallback"} and llm.is_available()):
            context = json.dumps(self.to_context(), ensure_ascii=False)
            prompt = build_user_prompt(question, context)
            text = llm.chat([
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ])
            if text:
                return text
        return offline

    def to_context(self):
        satellites = []
        for r in self.reports:
            s = r.sat
            satellites.append({
                "sat_id": s.sat_id,
                "name": s.name,
                "status": r.status,
                "status_label": r.status_label,
                "battery_pct": s.battery_pct,
                "temperature_c": s.temperature_c,
                "storage_pct": s.storage_pct,
                "radiation_alarm": s.radiation_alarm,
                "link_status": s.link_status,
                "payload_status": s.payload_status,
                "current_task": s.current_task,
                "findings": [
                    {"title": f.title, "detail": f.detail, "severity": f.severity, "suggestion": f.suggestion}
                    for f in r.findings
                ],
                "can_take_photo": r.can_photo,
                "photo_blockers": r.photo_blockers,
                "photo_notes": r.photo_notes,
            })
        return {"satellites": satellites}

    def daily_report(self) -> str:
        return build_markdown(self.reports)
