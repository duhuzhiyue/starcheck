# -*- coding: utf-8 -*-
"""读取遥测 CSV。"""
import csv
from typing import List

from .models import Satellite

REQUIRED_COLUMNS = [
    "sat_id", "name", "timestamp", "battery_pct", "temperature_c",
    "storage_pct", "radiation_alarm", "link_status", "payload_status",
    "current_task",
]


def _to_bool(value) -> bool:
    return str(value).strip().lower() in {"1", "true", "yes", "y", "是"}


def load_satellites(path: str) -> List[Satellite]:
    """从 CSV 读取卫星快照。

    文件要求：UTF-8 编码，第一行是字段名。
    """
    satellites: List[Satellite] = []
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None:
            raise ValueError("遥测文件没有表头")
        missing = [c for c in REQUIRED_COLUMNS if c not in reader.fieldnames]
        if missing:
            raise ValueError("遥测文件缺少列：" + ", ".join(missing))
        for line_no, row in enumerate(reader, start=2):
            try:
                satellites.append(Satellite(
                    sat_id=row["sat_id"].strip(),
                    name=row["name"].strip(),
                    timestamp=row["timestamp"].strip(),
                    battery_pct=float(row["battery_pct"]),
                    temperature_c=float(row["temperature_c"]),
                    storage_pct=float(row["storage_pct"]),
                    radiation_alarm=_to_bool(row["radiation_alarm"]),
                    link_status=row["link_status"].strip(),
                    payload_status=row["payload_status"].strip(),
                    current_task=row["current_task"].strip(),
                ))
            except (TypeError, ValueError) as exc:
                raise ValueError(f"第 {line_no} 行解析失败：{exc}") from exc
    if not satellites:
        raise ValueError("遥测文件里没有卫星数据")
    return satellites


def save_satellites_csv(satellites, path: str):
    """把当前卫星快照写成与 load_satellites 兼容的 CSV。"""
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=REQUIRED_COLUMNS)
        writer.writeheader()
        for s in satellites:
            writer.writerow({
                "sat_id": s.sat_id,
                "name": s.name,
                "timestamp": s.timestamp,
                "battery_pct": f"{s.battery_pct:g}",
                "temperature_c": f"{s.temperature_c:g}",
                "storage_pct": f"{s.storage_pct:g}",
                "radiation_alarm": 1 if s.radiation_alarm else 0,
                "link_status": s.link_status,
                "payload_status": s.payload_status,
                "current_task": s.current_task,
            })
