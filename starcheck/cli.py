# -*- coding: utf-8 -*-
"""星况巡检命令行入口。"""
import argparse
import json
import sys
from pathlib import Path

from . import llm
from .agent import StarCheckAgent
from .loader import load_satellites
from .models import SEVERITY_LABEL, SEVERITY_ORDER
from .paths import DEFAULT_DATA as DEFAULT_DATA_PATH, DEFAULT_REPORT as DEFAULT_REPORT_PATH
from .report import save_markdown
from .simulator import ConstellationSimulator, SimConfig

DEFAULT_DATA = str(DEFAULT_DATA_PATH)
DEFAULT_REPORT = str(DEFAULT_REPORT_PATH)


def _force_utf8():
    try:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8")
        if hasattr(sys.stderr, "reconfigure"):
            sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass


def _make_agent(data_path, use_llm=False):
    satellites = load_satellites(data_path)
    return StarCheckAgent(satellites, use_llm=use_llm)


def _overview(agent):
    counts = {"normal": 0, "warning": 0, "critical": 0}
    for r in agent.reports:
        counts[r.status] += 1
    lines = [
        "=== 星况巡检 ===",
        f"数据：{agent_data_path(agent)}",
        f"共 {len(agent.reports)} 颗星：正常 {counts['normal']} / 警告 {counts['warning']} / 严重 {counts['critical']}",
        "",
    ]
    reports = sorted(agent.reports, key=lambda r: SEVERITY_ORDER[r.status], reverse=True)
    for r in reports:
        s = r.sat
        lines.append(
            f"[{SEVERITY_LABEL[r.status]}] {s.sat_id} {s.name} | 电量 {s.battery_pct:g}% | "
            f"温度 {s.temperature_c:g}℃ | 存储 {s.storage_pct:g}% | 辐射 {'告警' if s.radiation_alarm else '正常'} | "
            f"链路 {s.link_status} | 当前任务 {s.current_task}"
        )
        for f in r.findings:
            lines.append(f"    - {f.title}：{f.detail}。建议：{f.suggestion}")
        if r.photo_blockers:
            lines.append("    - 拍摄判断：不建议继续拍摄（" + "；".join(r.photo_blockers) + "）")
        elif r.photo_notes:
            lines.append("    - 拍摄判断：可以拍摄，但" + "；".join(r.photo_notes))
        else:
            lines.append("    - 拍摄判断：可以继续拍摄")
        lines.append("")
    return "\n".join(lines)


def agent_data_path(agent):
    path = getattr(agent, "data_path", None)
    return path or "(未记录)"


def cmd_inspect(args):
    agent = _make_agent(args.data, use_llm=False)
    agent.data_path = args.data
    if args.json:
        print(json.dumps(agent.to_context(), ensure_ascii=False, indent=2))
    else:
        print(_overview(agent))


def cmd_ask(args):
    if args.llm and not llm.is_available():
        print("未检测到 STARCHECK_API_KEY / DEEPSEEK_API_KEY，自动使用离线规则模式。", file=sys.stderr)
    agent = _make_agent(args.data, use_llm=args.llm)
    print(agent.answer(args.question))


def cmd_chat(args):
    if args.llm and not llm.is_available():
        print("未检测到 STARCHECK_API_KEY / DEEPSEEK_API_KEY，自动使用离线规则模式。", file=sys.stderr)
    agent = _make_agent(args.data, use_llm=args.llm)
    print("=== 星况巡检对话 ===")
    print("可以问：今天哪颗星有问题？ / 3号星还能继续拍照吗？ / 生成今天的巡检报告")
    print("输入 exit 或 quit 退出。\n")
    while True:
        try:
            question = input("你 > ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n再见。")
            break
        if question.lower() in {"exit", "quit", "退出", "q"}:
            print("再见。")
            break
        if not question:
            continue
        print("星况巡检 > " + agent.answer(question))
        print()


def cmd_report(args):
    agent = _make_agent(args.data, use_llm=False)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    save_markdown(agent.reports, str(out), title=args.title)
    print(f"巡检报告已写入：{out}")


def cmd_demo(args):
    if args.llm and not llm.is_available():
        print("未检测到 STARCHECK_API_KEY / DEEPSEEK_API_KEY，自动使用离线规则模式。", file=sys.stderr)
    agent = _make_agent(args.data, use_llm=args.llm)
    agent.data_path = args.data
    print(_overview(agent))
    print("\n--- 追问 1 ---")
    print("你 > 3号星还能继续拍照吗？")
    print("星况巡检 > " + agent.answer("3号星还能继续拍照吗？"))
    print("\n--- 追问 2 ---")
    print("你 > 5号星链路怎么样？")
    print("星况巡检 > " + agent.answer("5号星链路怎么样？"))
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    save_markdown(agent.reports, str(out), title="星况巡检日报")
    print(f"\n日报已生成：{out}")


def cmd_sim(args):
    config = SimConfig()
    if args.config:
        raw = json.loads(Path(args.config).read_text(encoding="utf-8-sig"))
        merged = config.to_dict()
        merged.update(raw)
        config = SimConfig(**merged)
    if args.satellites is not None:
        config.satellite_count = args.satellites
    if args.seed is not None:
        config.seed = args.seed
    if args.step_seconds is not None:
        config.step_seconds = args.step_seconds
    try:
        sim = ConstellationSimulator(config)
    except ValueError as exc:
        print(f"参数错误：{exc}", file=sys.stderr)
        return
    for _ in range(args.steps):
        sim.step()
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    sim.export_csv(str(out))
    agent = StarCheckAgent(sim.satellites)
    print(f"已模拟 {config.satellite_count} 颗卫星 × {args.steps} 步（种子 {sim.actual_seed}，步长 {config.step_seconds}s）")
    print(f"遥测已导出：{out}")
    print(agent.answer("今天哪颗星有问题？"))


def build_parser():
    parser = argparse.ArgumentParser(
        prog="starcheck",
        description="星况巡检——卫星状态巡检小助手（规则引擎 + 可选大模型解释）",
    )
    sub = parser.add_subparsers(dest="command")

    p = sub.add_parser("inspect", help="批量巡检，打印所有卫星的状态")
    p.add_argument("--data", default=DEFAULT_DATA, help="遥测 CSV 文件")
    p.add_argument("--json", action="store_true", help="输出 JSON，便于程序调用")
    p.set_defaults(func=cmd_inspect)

    p = sub.add_parser("ask", help="问一个自然语言问题")
    p.add_argument("question", help="例如：3号星还能继续拍照吗？")
    p.add_argument("--data", default=DEFAULT_DATA, help="遥测 CSV 文件")
    p.add_argument("--llm", action="store_true", help="启用大模型解释（需要 API Key）")
    p.set_defaults(func=cmd_ask)

    p = sub.add_parser("chat", help="进入多轮对话")
    p.add_argument("--data", default=DEFAULT_DATA, help="遥测 CSV 文件")
    p.add_argument("--llm", action="store_true", help="启用大模型解释（需要 API Key）")
    p.set_defaults(func=cmd_chat)

    p = sub.add_parser("report", help="生成 Markdown 巡检日报")
    p.add_argument("--data", default=DEFAULT_DATA, help="遥测 CSV 文件")
    p.add_argument("--out", default=DEFAULT_REPORT, help="输出 Markdown 文件")
    p.add_argument("--title", default="星况巡检日报", help="报告标题")
    p.set_defaults(func=cmd_report)

    p = sub.add_parser("demo", help="一键跑演示（巡检 + 两个追问 + 生成日报）")
    p.add_argument("--data", default=DEFAULT_DATA, help="遥测 CSV 文件")
    p.add_argument("--out", default=DEFAULT_REPORT, help="日报输出文件")
    p.add_argument("--llm", action="store_true", help="启用大模型解释（需要 API Key）")
    p.set_defaults(func=cmd_demo)

    p = sub.add_parser("sim", help="运行动态模拟器，生成随机演化的遥测 CSV")
    p.add_argument("--satellites", type=int, default=None, help="卫星数量（默认 6）")
    p.add_argument("--steps", type=int, default=20, help="模拟步数")
    p.add_argument("--seed", type=int, default=None, help="随机种子；0 表示随机")
    p.add_argument("--step-seconds", type=int, default=None, help="每个仿真步的虚拟秒数")
    p.add_argument("--config", default=None, help="JSON 模拟参数文件（可选）")
    p.add_argument("--out", default=str(Path(DEFAULT_REPORT).parent / "sim_telemetry.csv"),
                   help="导出的遥测 CSV")
    p.set_defaults(func=cmd_sim)

    return parser


def main(argv=None):
    _force_utf8()
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "command", None):
        parser.print_help()
        return
    args.func(args)


if __name__ == "__main__":
    main()
