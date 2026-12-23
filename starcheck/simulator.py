# -*- coding: utf-8 -*-
"""可参数化的卫星星座模拟器。

不是真实轨道/热控模型，而是一个“看起来合理、可解释、可复现”的离散时间模拟：
电量随光照和任务耗电变化，温度随任务升温和散热变化，存储随拍摄/下传变化，
链路、辐射、载荷和任务状态随机切换。
"""
import random
from dataclasses import dataclass, fields
from datetime import datetime, timedelta
from typing import List

from .loader import save_satellites_csv
from .models import Satellite


@dataclass
class SimConfig:
    satellite_count: int = 6
    seed: int = 0                 # 0 表示每次随机
    step_seconds: int = 10        # 每个仿真步代表的虚拟秒数
    update_ms: int = 800          # 界面刷新间隔

    # 初始状态范围
    initial_battery_min: float = 35.0
    initial_battery_max: float = 95.0
    initial_temperature_min: float = 40.0
    initial_temperature_max: float = 75.0
    initial_storage_min: float = 20.0
    initial_storage_max: float = 85.0

    # 光照与能源
    sunlight_fraction: float = 0.6
    solar_charge_rate: float = 2.0
    base_drain_rate: float = 0.45
    task_drain_rate: float = 1.1

    # 温度
    ambient_temperature: float = 15.0
    task_heat_rate: float = 3.0
    cooling_rate: float = 0.04
    temperature_noise: float = 0.5

    # 存储、链路、随机事件
    storage_growth_rate: float = 1.2
    downlink_rate: float = 2.5
    link_offline_prob: float = 0.05
    link_recover_prob: float = 0.25
    radiation_prob: float = 0.004
    radiation_recover_prob: float = 0.2
    payload_fault_prob: float = 0.001
    payload_repair_prob: float = 0.1
    task_start_prob: float = 0.4

    def validate(self) -> List[str]:
        issues = []
        if not 1 <= self.satellite_count <= 100:
            issues.append("卫星数量需要在 1–100 之间")
        if not 0 <= self.seed <= 2_147_483_647:
            issues.append("随机种子需要在 0–2147483647 之间")
        if not 1 <= self.step_seconds <= 3600:
            issues.append("仿真步长需要在 1–3600 秒之间")
        if not 100 <= self.update_ms <= 10000:
            issues.append("刷新间隔需要在 100–10000 毫秒之间")
        for name, lo, hi in [
            ("initial_battery_min", 0, 100), ("initial_battery_max", 0, 100),
            ("initial_temperature_min", -50, 150), ("initial_temperature_max", -50, 150),
            ("initial_storage_min", 0, 100), ("initial_storage_max", 0, 100),
        ]:
            v = getattr(self, name)
            if not lo <= v <= hi:
                issues.append(f"{name} 需要在 {lo}–{hi} 之间")
        if self.initial_battery_min > self.initial_battery_max:
            issues.append("初始电量下限不能大于上限")
        if self.initial_temperature_min > self.initial_temperature_max:
            issues.append("初始温度下限不能大于上限")
        if self.initial_storage_min > self.initial_storage_max:
            issues.append("初始存储下限不能大于上限")
        if not 0 <= self.sunlight_fraction <= 1:
            issues.append("光照占比需要在 0–1 之间")
        for name in ("solar_charge_rate", "base_drain_rate", "task_drain_rate",
                     "task_heat_rate", "storage_growth_rate", "downlink_rate",
                     "temperature_noise"):
            if getattr(self, name) < 0:
                issues.append(f"{name} 不能为负数")
        if not 0 <= self.cooling_rate <= 1:
            issues.append("散热系数需要在 0–1 之间")
        for name in ("link_offline_prob", "link_recover_prob", "radiation_prob",
                     "radiation_recover_prob", "payload_fault_prob",
                     "payload_repair_prob", "task_start_prob"):
            if not 0 <= getattr(self, name) <= 1:
                issues.append(f"{name} 是概率，需要在 0–1 之间")
        return issues

    def to_dict(self):
        return {f.name: getattr(self, f.name) for f in fields(self)}


@dataclass
class _SatState:
    phase: float
    task_remaining: int


class ConstellationSimulator:
    def __init__(self, config: SimConfig = None):
        self.config = config or SimConfig()
        issues = self.config.validate()
        if issues:
            raise ValueError("；".join(issues))
        self.actual_seed = 0
        self.step_count = 0
        self.elapsed_seconds = 0
        self.start_time = datetime.now().replace(microsecond=0)
        self.satellites: List[Satellite] = []
        self._states: List[_SatState] = []
        self.rng = random.Random()
        self.reset()

    def reset(self):
        cfg = self.config
        self.actual_seed = cfg.seed or random.randint(1, 2_147_483_647)
        self.rng = random.Random(self.actual_seed)
        self.step_count = 0
        self.elapsed_seconds = 0
        self.start_time = datetime.now().replace(microsecond=0)
        self.satellites = []
        self._states = []
        for i in range(cfg.satellite_count):
            sat = Satellite(
                sat_id=f"S{i + 1}",
                name=f"模拟星-{i + 1:02d}",
                timestamp=self._timestamp(),
                battery_pct=round(self.rng.uniform(cfg.initial_battery_min, cfg.initial_battery_max), 1),
                temperature_c=round(self.rng.uniform(cfg.initial_temperature_min, cfg.initial_temperature_max), 1),
                storage_pct=round(self.rng.uniform(cfg.initial_storage_min, cfg.initial_storage_max), 1),
                radiation_alarm=self.rng.random() < min(0.05, cfg.radiation_prob * 2),
                link_status="offline" if self.rng.random() < cfg.link_offline_prob else "online",
                payload_status="fault" if self.rng.random() < cfg.payload_fault_prob else "normal",
                current_task=self.rng.choice(["待机", "遥感拍摄", "数据下传"]),
            )
            self.satellites.append(sat)
            self._states.append(_SatState(
                phase=self.rng.random(),
                task_remaining=self.rng.randint(0, 8),
            ))

    def _timestamp(self) -> str:
        return (self.start_time + timedelta(seconds=self.elapsed_seconds)).strftime("%Y-%m-%d %H:%M:%S")

    @staticmethod
    def _clamp(v, lo, hi):
        return max(lo, min(hi, v))

    def step(self):
        """推进一步模拟，随机改变所有卫星的状态。"""
        cfg = self.config
        self.step_count += 1
        self.elapsed_seconds += cfg.step_seconds
        phase_step = 1.0 / 60.0

        for sat, state in zip(self.satellites, self._states):
            state.phase = (state.phase + phase_step) % 1.0
            sunlit = state.phase < cfg.sunlight_fraction

            # 随机事件：链路、辐射、载荷
            if sat.link_status == "online":
                if self.rng.random() < cfg.link_offline_prob:
                    sat.link_status = "offline"
            else:
                if self.rng.random() < cfg.link_recover_prob:
                    sat.link_status = "online"

            if not sat.radiation_alarm:
                if self.rng.random() < cfg.radiation_prob:
                    sat.radiation_alarm = True
            elif self.rng.random() < cfg.radiation_recover_prob:
                sat.radiation_alarm = False

            if sat.payload_status == "normal":
                if self.rng.random() < cfg.payload_fault_prob:
                    sat.payload_status = "fault"
            elif self.rng.random() < cfg.payload_repair_prob:
                sat.payload_status = "normal"

            # 任务延续 / 结束
            if sat.current_task != "待机" and state.task_remaining > 0:
                state.task_remaining -= 1
            else:
                sat.current_task = "待机"
                state.task_remaining = 0

            # 电量：光照充电 - 基础耗电 - 任务耗电
            charge = cfg.solar_charge_rate if sunlit else 0.0
            drain = cfg.base_drain_rate
            if sat.current_task in ("遥感拍摄", "数据下传"):
                drain += cfg.task_drain_rate
            sat.battery_pct = round(self._clamp(
                sat.battery_pct + charge - drain + self.rng.uniform(-0.15, 0.15), 0, 100
            ), 1)

            # 温度：任务升温，向环境温度散热
            heat = cfg.task_heat_rate if sat.current_task in ("遥感拍摄", "数据下传") else 0.0
            cooling = cfg.cooling_rate * max(sat.temperature_c - cfg.ambient_temperature, 0)
            sat.temperature_c = round(self._clamp(
                sat.temperature_c + heat - cooling + self.rng.uniform(-cfg.temperature_noise, cfg.temperature_noise),
                -20, 120
            ), 1)

            # 存储：拍摄增长，链路在线时下传
            if sat.current_task == "遥感拍摄":
                sat.storage_pct += cfg.storage_growth_rate + self.rng.uniform(-0.2, 0.2)
            if sat.link_status == "online" and (sat.current_task == "数据下传" or sat.storage_pct > 80):
                sat.storage_pct -= cfg.downlink_rate + self.rng.uniform(-0.2, 0.2)
            sat.storage_pct = round(self._clamp(sat.storage_pct, 0, 100), 1)

            # 状态驱动的任务切换
            if sat.payload_status == "fault" or sat.radiation_alarm or sat.battery_pct < 12:
                sat.current_task = "待机"
                state.task_remaining = 0
            elif sat.temperature_c > 88:
                sat.current_task = "散热"
                state.task_remaining = 0
            elif sat.storage_pct > 92 and sat.link_status == "online":
                sat.current_task = "数据下传"
                state.task_remaining = 1
            elif (sat.current_task == "待机" and sat.battery_pct > 35
                  and sat.temperature_c < 75 and self.rng.random() < cfg.task_start_prob):
                sat.current_task = self.rng.choice(["遥感拍摄", "数据下传", "遥感拍摄"])
                state.task_remaining = self.rng.randint(3, 10)

            sat.timestamp = self._timestamp()

    def export_csv(self, path: str):
        save_satellites_csv(self.satellites, path)
