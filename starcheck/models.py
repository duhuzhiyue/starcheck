# -*- coding: utf-8 -*-
"""星况巡检的数据结构。"""
from dataclasses import dataclass, field
from typing import List

SEVERITY_ORDER = {"normal": 0, "warning": 1, "critical": 2}
SEVERITY_LABEL = {"normal": "正常", "warning": "警告", "critical": "严重"}


@dataclass
class Satellite:
    """一颗卫星当前时刻的遥测快照。"""

    sat_id: str
    name: str
    timestamp: str
    battery_pct: float
    temperature_c: float
    storage_pct: float
    radiation_alarm: bool
    link_status: str
    payload_status: str
    current_task: str


@dataclass
class Finding:
    """一条规则命中的巡检结果。"""

    sat_id: str
    code: str
    severity: str
    title: str
    detail: str
    suggestion: str


@dataclass
class SatelliteReport:
    """一颗卫星的巡检报告。"""

    sat: Satellite
    findings: List[Finding] = field(default_factory=list)
    can_photo: bool = True
    photo_blockers: List[str] = field(default_factory=list)
    photo_notes: List[str] = field(default_factory=list)

    @property
    def status(self) -> str:
        if not self.findings:
            return "normal"
        return max((f.severity for f in self.findings), key=lambda s: SEVERITY_ORDER[s])

    @property
    def status_label(self) -> str:
        return SEVERITY_LABEL[self.status]
