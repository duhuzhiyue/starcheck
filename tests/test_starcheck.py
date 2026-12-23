# -*- coding: utf-8 -*-
"""功能测试：规则判断、拍摄判断、智能体回答、日报生成。"""
import os
import tempfile
import unittest
from pathlib import Path

from starcheck.agent import StarCheckAgent
from starcheck.loader import load_satellites
from starcheck.models import Satellite
from starcheck.report import build_markdown
from starcheck.rules import inspect_satellite, can_take_photo
from starcheck.simulator import ConstellationSimulator, SimConfig

DATA = Path(__file__).resolve().parents[1] / "data" / "telemetry_sample.csv"


def make_sat(**overrides):
    values = dict(
        sat_id="S1", name="测试星", timestamp="2026-12-21 08:00:00",
        battery_pct=70, temperature_c=50, storage_pct=40,
        radiation_alarm=False, link_status="online",
        payload_status="normal", current_task="待机",
    )
    values.update(overrides)
    return Satellite(**values)


class TestRules(unittest.TestCase):
    def test_normal_satellite(self):
        r = inspect_satellite(make_sat())
        self.assertEqual(r.status, "normal")
        self.assertTrue(r.can_photo)
        self.assertEqual(r.findings, [])

    def test_battery_warning_and_critical(self):
        self.assertEqual(inspect_satellite(make_sat(battery_pct=25)).status, "warning")
        self.assertEqual(inspect_satellite(make_sat(battery_pct=15)).status, "critical")

    def test_temperature_critical_blocks_photo(self):
        r = inspect_satellite(make_sat(temperature_c=82))
        self.assertEqual(r.status, "critical")
        self.assertFalse(r.can_photo)
        self.assertTrue(any("温度" in x for x in r.photo_blockers))

    def test_radiation_alarm(self):
        r = inspect_satellite(make_sat(radiation_alarm=True))
        self.assertEqual(r.status, "critical")
        self.assertFalse(r.can_photo)

    def test_link_offline_does_not_block_photo_but_adds_note(self):
        s = make_sat(link_status="offline")
        r = inspect_satellite(s)
        self.assertEqual(r.status, "warning")
        self.assertTrue(r.can_photo)
        self.assertTrue(r.photo_notes)

    def test_storage_blocks_photo(self):
        r = inspect_satellite(make_sat(storage_pct=93))
        self.assertEqual(r.status, "warning")
        self.assertFalse(r.can_photo)


class TestSimulator(unittest.TestCase):
    def test_satellite_count_and_determinism(self):
        cfg = SimConfig(satellite_count=5, seed=42)
        a = ConstellationSimulator(cfg)
        b = ConstellationSimulator(cfg)
        self.assertEqual(len(a.satellites), 5)
        self.assertEqual([s.sat_id for s in a.satellites], ["S1", "S2", "S3", "S4", "S5"])
        a.step()
        b.step()
        self.assertEqual(a.satellites[0].battery_pct, b.satellites[0].battery_pct)
        self.assertEqual(a.satellites[0].temperature_c, b.satellites[0].temperature_c)
        self.assertEqual(a.step_count, 1)

    def test_state_changes_over_steps(self):
        sim = ConstellationSimulator(SimConfig(satellite_count=3, seed=7))
        before = [(s.battery_pct, s.temperature_c, s.storage_pct, s.link_status) for s in sim.satellites]
        for _ in range(10):
            sim.step()
        after = [(s.battery_pct, s.temperature_c, s.storage_pct, s.link_status) for s in sim.satellites]
        self.assertNotEqual(before, after)

    def test_invalid_config_rejected(self):
        with self.assertRaises(ValueError):
            ConstellationSimulator(SimConfig(satellite_count=0))

    def test_export_csv_roundtrip(self):
        sim = ConstellationSimulator(SimConfig(satellite_count=4, seed=1))
        sim.step()
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "sim.csv")
            sim.export_csv(path)
            loaded = load_satellites(path)
        self.assertEqual(len(loaded), 4)
        self.assertEqual(loaded[0].sat_id, "S1")


class TestAgent(unittest.TestCase):
    def setUp(self):
        self.agent = StarCheckAgent(load_satellites(str(DATA)))

    def test_anomaly_overview(self):
        ans = self.agent.answer("今天哪颗星有问题？")
        self.assertIn("严重 2", ans)
        self.assertIn("S3", ans)

    def test_follow_up_s3_photo(self):
        ans = self.agent.answer("3号星还能继续拍照吗？")
        self.assertIn("S3", ans)
        self.assertIn("不建议", ans)
        self.assertIn("温度", ans)

    def test_follow_up_s5_link(self):
        ans = self.agent.answer("5号星链路怎么样？")
        self.assertIn("offline", ans)

    def test_daily_report(self):
        text = build_markdown(self.agent.reports)
        self.assertIn("星况巡检日报", text)
        self.assertIn("温度过高", text)
        self.assertIn("立即处理", text)


if __name__ == "__main__":
    unittest.main()
