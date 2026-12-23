# -*- coding: utf-8 -*-
"""星况巡检 Windows 桌面版（Tkinter，无第三方依赖）。"""
import sys
import tkinter as tk
from dataclasses import fields
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from . import llm
from .agent import StarCheckAgent
from .loader import load_satellites, save_satellites_csv
from .models import SEVERITY_LABEL
from .paths import DEFAULT_DATA, DEFAULT_REPORT
from .report import save_markdown
from .simulator import ConstellationSimulator, SimConfig

FONT = "Microsoft YaHei UI" if sys.platform == "win32" else "Noto Sans CJK SC"
NAVY = "#0B2545"
TEAL = "#0B7285"
BG = "#EEF3F7"
WHITE = "#FFFFFF"
DARK = "#1F2937"
GRAY = "#64748B"
BORDER = "#D8E2E9"
GREEN = "#2E7D32"
ORANGE = "#C77700"
RED = "#C0392B"


class StarCheckApp:
    def __init__(self, root, data_path=None, use_llm=False):
        self.root = root
        self.data_path = data_path or DEFAULT_DATA
        self.report_path = DEFAULT_REPORT
        self.agent = None
        self.sim_config = SimConfig()
        self.simulator = None
        self.sim_running = False
        self.sim_after_id = None
        self.mode = "file"
        self.llm_var = tk.BooleanVar(value=use_llm)
        self.summary_vars = {
            "normal": tk.StringVar(value="0"),
            "warning": tk.StringVar(value="0"),
            "critical": tk.StringVar(value="0"),
        }
        self._style()
        self._build_ui()
        self.load_data(self.data_path)

    # ---------- 样式 ----------
    def _style(self):
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("Star.Treeview", background=WHITE, foreground=DARK,
                        rowheight=30, fieldbackground=WHITE, font=(FONT, 10), borderwidth=0)
        style.configure("Star.Treeview.Heading", background=NAVY, foreground=WHITE,
                        font=(FONT, 10, "bold"), relief="flat")
        style.map("Star.Treeview",
                  background=[("selected", "#D6EEEE")],
                  foreground=[("selected", NAVY)])
        style.configure("Star.Vertical.TScrollbar", background="#E6F4F4")

    # ---------- 界面 ----------
    def _build_ui(self):
        self.root.configure(bg=BG)
        # 顶部栏
        header = tk.Frame(self.root, bg=NAVY, height=82)
        header.pack(fill="x")
        header.pack_propagate(False)
        tk.Label(header, text="星况巡检", bg=NAVY, fg=WHITE,
                 font=(FONT, 24, "bold")).pack(side="left", padx=(26, 12), pady=14)
        tk.Label(header, text="卫星状态巡检智能体 · 本地版", bg=NAVY, fg="#C9DCE6",
                 font=(FONT, 12)).pack(side="left", pady=(30, 0))
        tk.Label(header, text="Python 标准库 · 无第三方依赖", bg=NAVY, fg="#8FB3C4",
                 font=(FONT, 9)).pack(side="right", padx=26, pady=(30, 0))

        main = tk.Frame(self.root, bg=BG)
        main.pack(fill="both", expand=True)

        # 左侧控制台
        left = tk.Frame(main, bg=WHITE, width=330, highlightbackground=BORDER, highlightthickness=1)
        left.pack(side="left", fill="y", padx=(14, 0), pady=14)
        left.pack_propagate(False)
        inner = tk.Frame(left, bg=WHITE)
        inner.pack(fill="both", expand=True, padx=16, pady=14)

        tk.Label(inner, text="控制台", bg=WHITE, fg=NAVY, font=(FONT, 15, "bold")).pack(anchor="w")
        tk.Label(inner, text="遥测文件", bg=WHITE, fg=GRAY, font=(FONT, 10)).pack(anchor="w", pady=(10, 2))
        self.path_label = tk.Label(inner, text=Path(self.data_path).name, bg=WHITE, fg=DARK,
                                   font=(FONT, 9), wraplength=285, justify="left")
        self.path_label.pack(anchor="w")
        self._button(inner, "选择 CSV 文件", self.choose_file).pack(fill="x", pady=(6, 3))
        self._button(inner, "重新巡检", self.reload).pack(fill="x", pady=3)
        self._button(inner, "生成巡检日报", self.generate_report).pack(fill="x", pady=3)

        self.llm_label = tk.Label(inner, text="大模型解释：未配置（离线模式）", bg=WHITE, fg=GRAY,
                                  font=(FONT, 9), wraplength=285, justify="left")
        self.llm_label.pack(anchor="w", pady=(8, 0))
        self.llm_check = tk.Checkbutton(
            inner, text="使用大模型解释（需 API Key）", variable=self.llm_var,
            command=self.on_llm_toggle, bg=WHITE, activebackground=WHITE,
            fg=DARK, font=(FONT, 9), anchor="w", highlightthickness=0
        )
        self.llm_check.pack(anchor="w", pady=(2, 6))
        self._update_llm_label()

        tk.Label(inner, text="快速提问", bg=WHITE, fg=NAVY, font=(FONT, 12, "bold")).pack(anchor="w", pady=(4, 4))
        quick_questions = [
            "今天哪颗星有问题？",
            "3号星还能继续拍照吗？",
            "5号星链路怎么样？",
            "生成今天的巡检报告",
        ]
        for q in quick_questions:
            self._button(inner, q, lambda text=q: self.ask(text), small=True, wrap=True).pack(fill="x", pady=2)

        # 右侧：状态表 + 对话
        right = tk.Frame(main, bg=BG)
        right.pack(side="left", fill="both", expand=True, padx=14, pady=14)
        right.rowconfigure(0, weight=0)
        right.rowconfigure(1, weight=0)
        right.rowconfigure(2, weight=3)
        right.rowconfigure(3, weight=2)
        right.columnconfigure(0, weight=1)

        # 模拟器工具栏
        toolbar = tk.Frame(right, bg=BG)
        toolbar.grid(row=0, column=0, sticky="ew", pady=(0, 8))

        def tb(text, command):
            btn = tk.Button(
                toolbar, text=text, command=command, bg="#E6F4F4", fg=NAVY,
                activebackground="#CFE9E9", activeforeground=NAVY, relief="flat",
                bd=0, font=(FONT, 9), padx=8, pady=4, cursor="hand2",
            )
            btn.pack(side="left", padx=(0, 5))
            return btn

        tb("模拟器设置", self.open_sim_settings)
        self.sim_toggle_btn = tb("开始模拟", self.toggle_sim)
        tb("单步", self.step_sim)
        tb("重置", self.reset_sim)
        tb("导出 CSV", self.export_csv)
        self.sim_state_label = tk.Label(toolbar, text="状态：未启动", bg=BG, fg=GRAY, font=(FONT, 9))
        self.sim_state_label.pack(side="right", padx=(8, 0))
        self.sim_time_label = tk.Label(toolbar, text="数据源：CSV", bg=BG, fg=NAVY, font=(FONT, 9, "bold"))
        self.sim_time_label.pack(side="right", padx=(8, 0))

        # 状态汇总卡片
        summary = tk.Frame(right, bg=BG)
        summary.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        for i, (key, label, color, bgcolor) in enumerate([
            ("normal", "正常", GREEN, "#EAF7EA"),
            ("warning", "警告", ORANGE, "#FFF6DD"),
            ("critical", "严重", RED, "#FDE8E8"),
        ]):
            card = tk.Frame(summary, bg=bgcolor, highlightbackground=color, highlightthickness=1)
            card.grid(row=0, column=i, sticky="ew", padx=(0 if i == 0 else 8, 0))
            summary.columnconfigure(i, weight=1)
            tk.Label(card, textvariable=self.summary_vars[key], bg=bgcolor, fg=color,
                     font=(FONT, 22, "bold")).pack(pady=(8, 0))
            tk.Label(card, text=label, bg=bgcolor, fg=DARK, font=(FONT, 10)).pack(pady=(0, 8))

        # 卫星表格
        table_frame = tk.Frame(right, bg=WHITE, highlightbackground=BORDER, highlightthickness=1)
        table_frame.grid(row=2, column=0, sticky="nsew")
        table_frame.rowconfigure(1, weight=1)
        table_frame.columnconfigure(0, weight=1)
        table_frame.columnconfigure(1, weight=0)
        tk.Label(table_frame, text="卫星状态", bg=WHITE, fg=NAVY, font=(FONT, 12, "bold")).grid(
            row=0, column=0, sticky="w", padx=12, pady=(10, 4))
        columns = ("sat", "status", "battery", "temperature", "storage", "radiation", "link", "payload", "task")
        headings = ("卫星", "状态", "电量", "温度", "存储", "辐射", "链路", "载荷", "当前任务")
        widths = (120, 58, 55, 55, 55, 55, 70, 65, 110)
        self.tree = ttk.Treeview(table_frame, columns=columns, show="headings",
                                 style="Star.Treeview", height=7, selectmode="browse")
        for col, head, width in zip(columns, headings, widths):
            self.tree.heading(col, text=head)
            self.tree.column(col, width=width, minwidth=50, anchor="center" if col != "sat" and col != "task" else "w")
        self.tree.tag_configure("normal", background="#EAF7EA")
        self.tree.tag_configure("warning", background="#FFF6DD")
        self.tree.tag_configure("critical", background="#FDE8E8")
        self.tree.grid(row=1, column=0, sticky="nsew", padx=(12, 0), pady=(0, 10))
        scroll = ttk.Scrollbar(table_frame, orient="vertical", command=self.tree.yview,
                               style="Star.Vertical.TScrollbar")
        scroll.grid(row=1, column=1, sticky="ns", pady=(0, 10))
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.bind("<Double-1>", self.on_row_double_click)

        # 对话区
        chat_frame = tk.Frame(right, bg=WHITE, highlightbackground=BORDER, highlightthickness=1)
        chat_frame.grid(row=3, column=0, sticky="nsew", pady=(10, 0))
        chat_frame.rowconfigure(1, weight=1)
        chat_frame.columnconfigure(0, weight=1)
        tk.Label(chat_frame, text="对话", bg=WHITE, fg=NAVY, font=(FONT, 12, "bold")).grid(
            row=0, column=0, sticky="w", padx=12, pady=(10, 4))
        self.chat = tk.Text(chat_frame, height=8, wrap="word", state="disabled",
                            bg=WHITE, fg=DARK, font=(FONT, 10), relief="flat",
                            padx=10, pady=8, highlightthickness=0)
        self.chat.grid(row=1, column=0, columnspan=2, sticky="nsew", padx=(12, 0), pady=(0, 6))
        chat_scroll = ttk.Scrollbar(chat_frame, orient="vertical", command=self.chat.yview,
                                    style="Star.Vertical.TScrollbar")
        chat_scroll.grid(row=1, column=1, sticky="ns", pady=(0, 6))
        self.chat.configure(yscrollcommand=chat_scroll.set)
        self.chat.tag_configure("user", foreground=TEAL, font=(FONT, 10, "bold"))
        self.chat.tag_configure("agent", foreground=DARK, font=(FONT, 10))
        self.chat.tag_configure("system", foreground=GRAY, font=(FONT, 9))

        input_frame = tk.Frame(chat_frame, bg=WHITE)
        input_frame.grid(row=2, column=0, columnspan=2, sticky="ew", padx=12, pady=(0, 10))
        input_frame.columnconfigure(0, weight=1)
        self.entry = tk.Entry(input_frame, font=(FONT, 10), relief="flat", bg="#F4F7FA",
                              fg=DARK, insertbackground=DARK, highlightbackground=BORDER, highlightthickness=1)
        self.entry.grid(row=0, column=0, sticky="ew", ipady=7)
        self.entry.bind("<Return>", lambda _event: self.ask())
        send = tk.Button(input_frame, text="发送", command=self.ask, bg=TEAL, fg=WHITE,
                         activebackground="#095C68", activeforeground=WHITE, relief="flat",
                         padx=16, pady=6, font=(FONT, 10, "bold"), cursor="hand2", bd=0)
        send.grid(row=0, column=1, padx=(8, 0))

        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.entry.focus_set()

    def _button(self, parent, text, command, small=False, wrap=False):
        btn = tk.Button(
            parent, text=text, command=command, bg="#E6F4F4", fg=NAVY,
            activebackground="#CFE9E9", activeforeground=NAVY, relief="flat",
            bd=0, font=(FONT, 9 if small else 10, "bold" if not small else "normal"),
            anchor="w" if small else "center", cursor="hand2",
            padx=10, pady=6 if small else 8, justify="left", wraplength=270 if wrap else 0
        )
        return btn

    # ---------- 数据与状态 ----------
    def _update_llm_label(self):
        if llm.is_available():
            self.llm_label.configure(text="大模型解释：已检测到 API Key（可用）", fg=TEAL)
        else:
            self.llm_label.configure(text="大模型解释：未配置 API Key（离线模式）", fg=GRAY)

    def on_llm_toggle(self):
        if self.llm_var.get() and not llm.is_available():
            self.llm_var.set(False)
            messagebox.showinfo(
                "大模型未配置",
                "没有检测到 STARCHECK_API_KEY / DEEPSEEK_API_KEY。\n"
                "设置环境变量并重启程序后，再勾选此选项。\n\n"
                "不勾选也能使用全部巡检、问答和日报功能。"
            )
        if self.agent is not None:
            self.agent.use_llm = self.llm_var.get()

    def load_data(self, path):
        self._pause_sim()
        self.mode = "file"
        self.simulator = None
        try:
            satellites = load_satellites(str(path))
        except Exception as exc:
            messagebox.showerror("读取遥测失败", str(exc))
            return False
        self.data_path = path
        self.path_label.configure(text=Path(path).name)
        self.agent = StarCheckAgent(satellites, use_llm=self.llm_var.get())
        self.refresh_table()
        self.update_summary()
        self.chat_clear()
        self._update_sim_labels()
        self.append_chat("系统", f"已加载 {len(satellites)} 颗卫星（{Path(path).name}）", "system")
        self.append_chat("系统", "可以直接提问，也可以点击左侧的快捷问题。", "system")
        return True

    def reload(self):
        if self.mode == "sim" and self.simulator is not None:
            self.agent.set_satellites(self.simulator.satellites)
            self.refresh_table()
            self.update_summary()
            self._update_sim_labels()
            self.append_chat("系统", "已按当前模拟状态重新巡检。", "system")
        elif self.data_path:
            self.load_data(self.data_path)

    def choose_file(self):
        path = filedialog.askopenfilename(
            title="选择遥测 CSV",
            filetypes=[("CSV 文件", "*.csv"), ("所有文件", "*.*")],
            initialdir=str(DEFAULT_DATA.parent),
        )
        if path:
            self.load_data(path)

    # ---------- 模拟器 ----------
    def open_sim_settings(self):
        SimSettingsDialog(self.root, self.sim_config, self.apply_sim_config)

    def _update_sim_labels(self):
        if not hasattr(self, "sim_time_label"):
            return
        if self.mode == "sim" and self.simulator is not None:
            sec = int(self.simulator.elapsed_seconds)
            h, rem = divmod(sec, 3600)
            m, s = divmod(rem, 60)
            self.sim_time_label.configure(
                text=f"模拟时间 T+{h:02d}:{m:02d}:{s:02d} · 第 {self.simulator.step_count} 步"
            )
            self.sim_state_label.configure(text="状态：运行中" if self.sim_running else "状态：已暂停")
        else:
            self.sim_time_label.configure(text="数据源：CSV 静态快照")
            self.sim_state_label.configure(text="状态：未启动")

    def _pause_sim(self):
        self.sim_running = False
        if self.sim_after_id is not None:
            try:
                self.root.after_cancel(self.sim_after_id)
            except Exception:
                pass
            self.sim_after_id = None
        if hasattr(self, "sim_toggle_btn"):
            self.sim_toggle_btn.configure(text="开始模拟")
        self._update_sim_labels()

    def _create_simulator(self, config, hint=True):
        self._pause_sim()
        self.sim_config = config
        self.simulator = ConstellationSimulator(config)
        self.mode = "sim"
        self.agent = StarCheckAgent(self.simulator.satellites, use_llm=self.llm_var.get())
        self.path_label.configure(
            text=f"模拟器：{config.satellite_count} 颗星 · 种子 {self.simulator.actual_seed}"
        )
        self.refresh_table()
        self.update_summary()
        self._update_sim_labels()
        self.chat_clear()
        self.append_chat(
            "系统",
            f"模拟器已创建：{config.satellite_count} 颗卫星，种子 {self.simulator.actual_seed}。",
            "system",
        )
        if hint:
            self.append_chat("系统", "点击“开始模拟”让电量、温度、存储、链路等随时间随机变化。", "system")

    def apply_sim_config(self, config):
        try:
            self._create_simulator(config, hint=False)
            self.append_chat("系统", "新参数已生效，模拟器开始按新配置运行。", "system")
            self._start_sim()
        except Exception as exc:
            messagebox.showerror("模拟器参数错误", str(exc))

    def toggle_sim(self):
        if self.mode != "sim" or self.simulator is None:
            self._create_simulator(self.sim_config, hint=False)
        if self.sim_running:
            self._pause_sim()
        else:
            self._start_sim()

    def _start_sim(self):
        if self.simulator is None:
            self._create_simulator(self.sim_config, hint=False)
        self.sim_running = True
        self.sim_toggle_btn.configure(text="暂停模拟")
        self._update_sim_labels()
        self._sim_tick()

    def _sim_tick(self):
        if not self.sim_running or self.simulator is None:
            return
        self.simulator.step()
        self.agent.set_satellites(self.simulator.satellites)
        self.agent.use_llm = self.llm_var.get()
        self.refresh_table()
        self.update_summary()
        self._update_sim_labels()
        delay = max(100, int(self.sim_config.update_ms))
        self.sim_after_id = self.root.after(delay, self._sim_tick)

    def step_sim(self):
        if self.mode != "sim" or self.simulator is None:
            self._create_simulator(self.sim_config)
        self._pause_sim()
        self.simulator.step()
        self.agent.set_satellites(self.simulator.satellites)
        self.refresh_table()
        self.update_summary()
        self._update_sim_labels()

    def reset_sim(self):
        if self.mode != "sim" or self.simulator is None:
            self._create_simulator(self.sim_config)
            return
        self._pause_sim()
        self.simulator.reset()
        self.agent.set_satellites(self.simulator.satellites)
        self.refresh_table()
        self.update_summary()
        self._update_sim_labels()
        self.append_chat("系统", f"模拟器已重置（种子 {self.simulator.actual_seed}）。", "system")

    def export_csv(self):
        if not self.agent:
            return
        path = self.report_path.parent / "telemetry_export.csv"
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            save_satellites_csv(self.agent.satellites, str(path))
        except Exception as exc:
            messagebox.showerror("导出失败", str(exc))
            return
        self.append_chat("系统", f"当前遥测已导出：{path}", "system")
        messagebox.showinfo("已导出", f"当前遥测 CSV 已保存到：\n{path}")

    def on_close(self):
        self._pause_sim()
        self.root.destroy()

    def refresh_table(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        if not self.agent:
            return
        for r in self.agent.reports:
            s = r.sat
            values = (
                f"{s.sat_id} {s.name}",
                SEVERITY_LABEL[r.status],
                f"{s.battery_pct:g}%",
                f"{s.temperature_c:g}℃",
                f"{s.storage_pct:g}%",
                "告警" if s.radiation_alarm else "正常",
                s.link_status,
                s.payload_status,
                s.current_task,
            )
            self.tree.insert("", "end", values=values, tags=(r.status,))

    def update_summary(self):
        counts = {"normal": 0, "warning": 0, "critical": 0}
        if self.agent:
            for r in self.agent.reports:
                counts[r.status] += 1
        for key, var in self.summary_vars.items():
            var.set(str(counts[key]))

    # ---------- 对话 ----------
    def chat_clear(self):
        self.chat.configure(state="normal")
        self.chat.delete("1.0", "end")
        self.chat.configure(state="disabled")

    def append_chat(self, speaker, text, tag="agent"):
        self.chat.configure(state="normal")
        self.chat.insert("end", speaker + "\n", tag)
        self.chat.insert("end", text + "\n\n", "agent" if tag == "user" else tag)
        self.chat.see("end")
        self.chat.configure(state="disabled")

    def ask(self, question=None):
        if not self.agent:
            return
        q = question if question is not None else self.entry.get().strip()
        if not q:
            return
        self.entry.delete(0, "end")
        self.append_chat("你", q, "user")
        self.agent.use_llm = self.llm_var.get()
        if self.agent.use_llm and not llm.is_available():
            self.append_chat("系统", "未检测到 API Key，本次使用离线规则回答。", "system")
        try:
            answer = self.agent.answer(q)
        except Exception as exc:
            answer = f"出错了：{exc}"
        self.append_chat("星况巡检", answer, "agent")
        self.root.update_idletasks()

    def on_row_double_click(self, _event):
        selection = self.tree.selection()
        if not selection:
            return
        values = self.tree.item(selection[0], "values")
        sat_id = str(values[0]).split()[0]
        self.ask(f"{sat_id} 怎么样？")

    # ---------- 日报 ----------
    def generate_report(self):
        if not self.agent:
            return
        try:
            self.report_path.parent.mkdir(parents=True, exist_ok=True)
            save_markdown(self.agent.reports, str(self.report_path))
        except Exception as exc:
            messagebox.showerror("生成失败", str(exc))
            return
        self.append_chat("系统", f"巡检日报已生成：{self.report_path}", "system")
        messagebox.showinfo("已生成", f"巡检日报已保存到：\n{self.report_path}")


class SimSettingsDialog:
    """模拟器参数对话框。"""

    SECTIONS = [
        ("基本参数", [
            ("卫星数量", "satellite_count", int),
            ("随机种子（0=随机）", "seed", int),
            ("仿真步长（虚拟秒）", "step_seconds", int),
            ("刷新间隔（毫秒）", "update_ms", int),
            ("初始电量下限（%）", "initial_battery_min", float),
            ("初始电量上限（%）", "initial_battery_max", float),
        ]),
        ("能源与热", [
            ("光照占比（0–1）", "sunlight_fraction", float),
            ("光照充电（%/步）", "solar_charge_rate", float),
            ("基础耗电（%/步）", "base_drain_rate", float),
            ("任务耗电（%/步）", "task_drain_rate", float),
            ("环境温度（℃）", "ambient_temperature", float),
            ("任务升温（℃/步）", "task_heat_rate", float),
            ("散热系数（0–1）", "cooling_rate", float),
            ("温度噪声（℃）", "temperature_noise", float),
        ]),
        ("存储、链路与随机事件", [
            ("拍摄存储增长（%/步）", "storage_growth_rate", float),
            ("下传速率（%/步）", "downlink_rate", float),
            ("链路离线概率（0–1）", "link_offline_prob", float),
            ("链路恢复概率（0–1）", "link_recover_prob", float),
            ("辐射概率（0–1）", "radiation_prob", float),
            ("辐射恢复概率（0–1）", "radiation_recover_prob", float),
            ("载荷故障概率（0–1）", "payload_fault_prob", float),
            ("载荷修复概率（0–1）", "payload_repair_prob", float),
            ("任务开始概率（0–1）", "task_start_prob", float),
        ]),
    ]

    def __init__(self, parent, config, on_apply):
        self.parent = parent
        self.config = config
        self.on_apply = on_apply
        self.vars = {}
        self.win = tk.Toplevel(parent)
        self.win.title("模拟器参数")
        self.win.geometry("900x660")
        self.win.minsize(820, 600)
        self.win.configure(bg=BG)
        self.win.transient(parent)
        self.win.protocol("WM_DELETE_WINDOW", self.cancel)
        try:
            self.win.grab_set()
        except tk.TclError:
            pass
        self._build()

    @staticmethod
    def _fmt(value, typ):
        return str(value) if typ is int else f"{value:g}"

    def _build(self):
        frame = tk.Frame(self.win, bg=BG)
        frame.pack(fill="both", expand=True, padx=18, pady=14)
        tk.Label(frame, text="模拟器参数", bg=BG, fg=NAVY, font=(FONT, 16, "bold")).pack(anchor="w")
        tk.Label(
            frame,
            text="卫星数量、电量/温度/存储、链路与随机事件概率都可以调；概率用 0–1 的小数。种子填 0 表示每次随机。点“应用并开始”会按新参数重新生成卫星并立即开始模拟。",
            bg=BG, fg=GRAY, font=(FONT, 9), wraplength=820, justify="left",
        ).pack(anchor="w", pady=(2, 10))

        body = tk.Frame(frame, bg=BG)
        body.pack(fill="both", expand=True)
        row = 0
        for section, items in self.SECTIONS:
            tk.Label(body, text=section, bg=BG, fg=TEAL, font=(FONT, 11, "bold")).grid(
                row=row, column=0, columnspan=4, sticky="w", pady=(8, 3)
            )
            row += 1
            for i, (label, attr, typ) in enumerate(items):
                r = row + i // 2
                c = (i % 2) * 2
                tk.Label(body, text=label, bg=BG, fg=DARK, font=(FONT, 9),
                         anchor="e", width=22).grid(row=r, column=c, sticky="e", padx=(0, 4), pady=2)
                var = tk.StringVar(master=self.win, value=self._fmt(getattr(self.config, attr), typ))
                self.vars[attr] = (var, typ)
                tk.Entry(
                    body, textvariable=var, width=12, font=(FONT, 9), relief="flat",
                    bg="#F4F7FA", fg=DARK, highlightbackground=BORDER, highlightthickness=1,
                ).grid(row=r, column=c + 1, sticky="ew", padx=(0, 18), pady=2)
            row += (len(items) + 1) // 2

        body.columnconfigure(1, weight=1)
        body.columnconfigure(3, weight=1)

        buttons = tk.Frame(frame, bg=BG)
        buttons.pack(fill="x", pady=(12, 0))
        self._dialog_button(buttons, "恢复默认", self.restore_defaults, side="left")
        self._dialog_button(buttons, "取消", self.cancel, side="right")
        self._dialog_button(buttons, "应用并开始", self.apply, side="right", primary=True)

    def _dialog_button(self, parent, text, command, side="left", primary=False):
        btn = tk.Button(
            parent, text=text, command=command,
            bg=TEAL if primary else "#E6F4F4", fg=WHITE if primary else NAVY,
            activebackground="#095C68" if primary else "#CFE9E9",
            activeforeground=WHITE if primary else NAVY,
            relief="flat", bd=0, padx=16, pady=6, font=(FONT, 10, "bold"), cursor="hand2",
        )
        btn.pack(side=side, padx=(6, 0) if side == "right" else (0, 6))
        return btn

    def restore_defaults(self):
        defaults = SimConfig()
        for attr, (var, typ) in self.vars.items():
            var.set(self._fmt(getattr(defaults, attr), typ))

    def apply(self):
        values = {}
        for attr, (var, typ) in self.vars.items():
            raw = var.get().strip()
            try:
                values[attr] = typ(raw)
            except ValueError:
                messagebox.showerror("参数错误", f"{attr} 不是有效数字。", parent=self.win)
                return
        base = {f.name: getattr(self.config, f.name) for f in fields(SimConfig)}
        base.update(values)
        new_config = SimConfig(**base)
        issues = new_config.validate()
        if issues:
            messagebox.showerror("参数错误", "\n".join(issues), parent=self.win)
            return
        self.on_apply(new_config)
        self.win.destroy()

    def cancel(self):
        self.win.destroy()


def main():
    try:
        from ctypes import windll
        windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    root = tk.Tk()
    root.title("星况巡检 · 卫星状态巡检智能体")
    root.geometry("1200x860")
    root.minsize(1040, 720)
    StarCheckApp(root)
    root.mainloop()


def smoke_test():
    """打包后自检用：不进入主循环，检查界面、一次问答和模拟器推进一步。"""
    root = tk.Tk()
    root.withdraw()
    app = StarCheckApp(root)
    app.ask("3号星还能继续拍照吗？")
    root.update_idletasks()
    print("rows:", len(app.tree.get_children()))
    print("summary:", {k: v.get() for k, v in app.summary_vars.items()})
    print("chat_tail:", app.chat.get("1.0", "end").strip().splitlines()[-1])
    app.apply_sim_config(SimConfig(satellite_count=8, seed=42, update_ms=100))
    app.step_sim()
    print("sim_rows:", len(app.tree.get_children()), "sim_step:", app.simulator.step_count)
    root.destroy()


if __name__ == "__main__":
    main()
