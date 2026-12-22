# -*- coding: utf-8 -*-
"""巡检规则：把遥测数值变成可解释的异常项和建议。

规则刻意保持简单，方便大一同学阅读、修改和讲清楚。
"""
from .models import Finding, Satellite, SatelliteReport

# 所有阈值集中放在这里，答辩时可以直接展示“规则表”。
THRESHOLDS = {
    "battery_warning": 30.0,
    "battery_critical": 20.0,
    "temperature_warning": 70.0,
    "temperature_critical": 80.0,
    "storage_warning": 85.0,
    "storage_critical": 95.0,
    "photo_max_temperature": 75.0,
    "photo_min_battery": 30.0,
    "photo_max_storage": 90.0,
}


def _link_offline(sat: Satellite) -> bool:
    return str(sat.link_status).strip().lower() not in {"online", "connected", "正常"}


def _payload_fault(sat: Satellite) -> bool:
    return str(sat.payload_status).strip().lower() not in {"normal", "ok", "正常"}


def can_take_photo(sat: Satellite):
    """判断“现在还能不能继续拍照/遥感拍摄”。

    返回 (can, blockers, notes)：
    - blockers：阻断条件，命中后不建议继续拍；
    - notes：不阻断、但需要提醒的注意事项（例如链路离线，数据先存星上）。
    """
    blockers = []
    notes = []

    if sat.battery_pct < THRESHOLDS["photo_min_battery"]:
        blockers.append(f"电量 {sat.battery_pct:g}% 低于拍摄下限 {THRESHOLDS['photo_min_battery']:g}%")
    if sat.temperature_c > THRESHOLDS["photo_max_temperature"]:
        blockers.append(f"温度 {sat.temperature_c:g}℃ 高于拍摄上限 {THRESHOLDS['photo_max_temperature']:g}℃")
    if sat.storage_pct > THRESHOLDS["photo_max_storage"]:
        blockers.append(f"存储 {sat.storage_pct:g}% 高于拍摄上限 {THRESHOLDS['photo_max_storage']:g}%")
    if sat.radiation_alarm:
        blockers.append("存在辐射告警，暂不建议新增拍摄任务")
    if _payload_fault(sat):
        blockers.append(f"载荷状态为 {sat.payload_status}，需要先恢复载荷")

    if _link_offline(sat):
        notes.append("星地链路离线；如果现在拍摄，数据只能先存在星上，等链路恢复后再下传")

    return (len(blockers) == 0), blockers, notes


def inspect_satellite(sat: Satellite) -> SatelliteReport:
    """对一颗卫星执行全部规则，返回巡检报告。"""
    findings = []

    # 1) 电量
    if sat.battery_pct <= THRESHOLDS["battery_critical"]:
        findings.append(Finding(
            sat_id=sat.sat_id, code="BATTERY_CRITICAL", severity="critical",
            title="电量告急",
            detail=f"电量 {sat.battery_pct:g}% ≤ {THRESHOLDS['battery_critical']:g}%（严重阈值）",
            suggestion="关闭非必要载荷，优先充电；暂停新的大功耗任务。",
        ))
    elif sat.battery_pct <= THRESHOLDS["battery_warning"]:
        findings.append(Finding(
            sat_id=sat.sat_id, code="BATTERY_WARNING", severity="warning",
            title="电量偏低",
            detail=f"电量 {sat.battery_pct:g}% ≤ {THRESHOLDS['battery_warning']:g}%（预警阈值）",
            suggestion="减少拍摄，等待光照充电；必要时推迟非紧急任务。",
        ))

    # 2) 温度
    if sat.temperature_c >= THRESHOLDS["temperature_critical"]:
        findings.append(Finding(
            sat_id=sat.sat_id, code="TEMP_CRITICAL", severity="critical",
            title="温度过高",
            detail=f"温度 {sat.temperature_c:g}℃ ≥ {THRESHOLDS['temperature_critical']:g}℃（严重阈值）",
            suggestion="暂停载荷，进入散热/降频；确认散热面工作正常。",
        ))
    elif sat.temperature_c >= THRESHOLDS["temperature_warning"]:
        findings.append(Finding(
            sat_id=sat.sat_id, code="TEMP_WARNING", severity="warning",
            title="温度偏高",
            detail=f"温度 {sat.temperature_c:g}℃ ≥ {THRESHOLDS['temperature_warning']:g}℃（预警阈值）",
            suggestion="缩短单次拍摄时间，避免连续高负载计算。",
        ))

    # 3) 存储
    if sat.storage_pct >= THRESHOLDS["storage_critical"]:
        findings.append(Finding(
            sat_id=sat.sat_id, code="STORAGE_CRITICAL", severity="critical",
            title="存储将满",
            detail=f"存储占用 {sat.storage_pct:g}% ≥ {THRESHOLDS['storage_critical']:g}%（严重阈值）",
            suggestion="立即安排下传或清理过期数据，暂停新增数据采集。",
        ))
    elif sat.storage_pct >= THRESHOLDS["storage_warning"]:
        findings.append(Finding(
            sat_id=sat.sat_id, code="STORAGE_WARNING", severity="warning",
            title="存储偏高",
            detail=f"存储占用 {sat.storage_pct:g}% ≥ {THRESHOLDS['storage_warning']:g}%（预警阈值）",
            suggestion="安排下传，避免影响后续拍摄。",
        ))

    # 4) 辐射
    if sat.radiation_alarm:
        findings.append(Finding(
            sat_id=sat.sat_id, code="RADIATION", severity="critical",
            title="辐射告警",
            detail="遥测显示存在辐射告警（单粒子翻转/器件异常风险）",
            suggestion="暂停非必要载荷，切换冗余/备份，联系地面确认数据完整性。",
        ))

    # 5) 链路
    if _link_offline(sat):
        findings.append(Finding(
            sat_id=sat.sat_id, code="LINK_OFFLINE", severity="warning",
            title="链路离线",
            detail=f"星地链路状态为 {sat.link_status}",
            suggestion="数据先存星上，等待下一过站窗口再下传。",
        ))

    # 6) 载荷
    if _payload_fault(sat):
        findings.append(Finding(
            sat_id=sat.sat_id, code="PAYLOAD_FAULT", severity="critical",
            title="载荷故障",
            detail=f"载荷状态为 {sat.payload_status}",
            suggestion="停用故障载荷，切换备份或安排维修检查。",
        ))

    can_photo, blockers, notes = can_take_photo(sat)
    return SatelliteReport(sat, findings, can_photo, blockers, notes)
