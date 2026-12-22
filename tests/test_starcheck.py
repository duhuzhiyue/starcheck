# -*- coding: utf-8 -*-
"""功能测试：规则判断、拍摄判断、智能体回答、日报生成。"""
import unittest
from pathlib import Path

from starcheck.agent import StarCheckAgent
from starcheck.loader import load_satellites
from starcheck.models import Satellite
from starcheck.report import build_markdown
from starcheck.rules import inspect_satellite, can_take_photo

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
