#!/usr/bin/env python3
"""Local Ubuntu dashboard for the existing Autoware TLR scripts."""
from __future__ import annotations

import math
import queue
import re
import subprocess
import threading
import tkinter as tk
from collections import deque
from pathlib import Path
from tkinter import messagebox, ttk

ROOT = Path(__file__).resolve().parent
if not (ROOT / "tlr.sh").is_file() and (ROOT.parent / "tlr.sh").is_file():
    ROOT = ROOT.parent
MANAGER = ROOT / "tlr.sh"
from tlr_bags import BAGS, DEFAULT, names, session


def read_duration(path: Path) -> float | None:
    try:
        text = path.read_text(encoding="utf-8")
        match = re.search(r"(?m)^\s*duration:\s*\n\s*nanoseconds:\s*(\d+)", text)
        return int(match.group(1)) / 1e9 if match else None
    except OSError:
        return None


def command_args(*args: str) -> list[str]:
    return ["bash", str(MANAGER), *map(str, args)]


def fmt_time(seconds: float) -> str:
    s = max(0, int(seconds))
    return f"{s // 60:02d}:{s % 60:02d}"


class Dashboard:
    def __init__(self, root: tk.Tk):
        self.root = root
        root.title("Traffic Light Recognition • Controller")
        root.geometry("1000x740")
        root.minsize(780, 650)
        root.configure(bg="#eaf0f6")
        self.events = queue.Queue()
        self.busy = False
        self.viewer: subprocess.Popen | None = None
        self.controls: list[ttk.Button] = []
        self.duration = None
        self.selection = tk.StringVar(value=DEFAULT)
        self.summary = tk.StringVar()
        self.rate = tk.StringVar(value="3")
        self.loop = tk.BooleanVar(value=True)
        self.offset_slider = tk.DoubleVar(value=0)
        self.offset_text = tk.StringVar(value="0")
        self.system = tk.StringVar(value="Chưa kiểm tra")
        self.playback = tk.StringVar(value="Chưa kiểm tra")
        self.activity = tk.StringVar(value="Sẵn sàng")
        self.log_kind = tk.StringVar(value="pipeline")
        self.build()
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.after(100, self.pump)
        root.after(300, lambda: self.run("status"))

    def build(self):
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure("TFrame", background="#eaf0f6")
        style.configure("Card.TFrame", background="#ffffff")
        style.configure("TLabel", background="#eaf0f6", foreground="#243247", font=("Sans", 10))
        style.configure("Card.TLabel", background="#ffffff", foreground="#243247")
        style.configure("Head.TLabel", background="#eaf0f6", foreground="#142438", font=("Sans", 19, "bold"))
        style.configure("Section.TLabel", background="#ffffff", foreground="#142438", font=("Sans", 12, "bold"))
        style.configure("Value.TLabel", background="#ffffff", foreground="#176958", font=("Sans", 11, "bold"))
        style.configure("TButton", padding=(11, 7), font=("Sans", 10))
        style.configure("Primary.TButton", background="#176958", foreground="#ffffff")
        style.map("Primary.TButton", background=[("active", "#207e6a")])
        style.configure("Danger.TButton", background="#a7323a", foreground="#ffffff")
        style.map("Danger.TButton", background=[("active", "#bc414a")])
        style.configure("TCheckbutton", background="#ffffff", foreground="#243247")

        main = ttk.Frame(self.root, padding=18)
        main.pack(fill="both", expand=True)
        ttk.Label(main, text="Traffic Light Recognition", style="Head.TLabel").pack(anchor="w")
        ttk.Label(main, text="Autoware · ROS 2 · Điều khiển thực nghiệm").pack(anchor="w", pady=(2, 12))

        picker = ttk.Frame(main)
        picker.pack(fill="x", pady=(0, 8))
        ttk.Label(picker, text="Rosbag lần khởi chạy tới").pack(side="left")
        self.combo = ttk.Combobox(picker, textvariable=self.selection, state="readonly")
        self.combo.pack(side="left", fill="x", expand=True, padx=8)
        self.button(picker, "Quét lại", self.refresh)
        self.refresh()

        top = ttk.Frame(main)
        top.pack(fill="x")
        top.columnconfigure(0, weight=1)
        top.columnconfigure(1, weight=1)
        for index, (label, value) in enumerate([
            ("Hệ thống", self.system), ("Rosbag", self.playback)
        ]):
            card = ttk.Frame(top, style="Card.TFrame", padding=12)
            card.grid(row=0, column=index, sticky="nsew", padx=(0, 5) if index == 0 else (5, 0))
            ttk.Label(card, text=label, style="Card.TLabel").pack(anchor="w")
            ttk.Label(card, textvariable=value, style="Value.TLabel", wraplength=400).pack(anchor="w", pady=(3, 0))

        card = self.card(main, "Quản lý hệ thống")
        row = ttk.Frame(card, style="Card.TFrame")
        row.pack(fill="x")
        self.button(row, "Khởi chạy", self.start, "Primary.TButton")
        self.button(row, "Dừng hệ thống", lambda: self.run("stop"), "Danger.TButton")
        self.button(row, "Kiểm tra hệ thống", lambda: self.run("status"))
        self.button(row, "Mở RViz2", self.open_viewer, managed=False)

        card = self.card(main, "Điều khiển rosbag")
        row = ttk.Frame(card, style="Card.TFrame")
        row.pack(fill="x", pady=(0, 8))
        self.button(row, "Tạm dừng", lambda: self.bag("pause"))
        self.button(row, "Tiếp tục", lambda: self.bag("resume"))
        self.button(row, "Về đầu", self.restart)
        self.button(row, "Message kế", lambda: self.bag("step"))
        self.button(row, "Trạng thái", lambda: self.bag("status"))

        rate_row = ttk.Frame(card, style="Card.TFrame")
        rate_row.pack(fill="x", pady=(0, 8))
        ttk.Label(rate_row, text="Tốc độ", style="Card.TLabel").pack(side="left", padx=(0, 8))
        ttk.Combobox(rate_row, textvariable=self.rate, values=("0.5", "1", "2", "3", "5"),
                     width=6, state="readonly").pack(side="left")
        ttk.Label(rate_row, text="x", style="Card.TLabel").pack(side="left", padx=(3, 8))
        self.button(rate_row, "Áp dụng tốc độ", lambda: self.bag("rate", self.rate.get()))
        ttk.Checkbutton(rate_row, text="Phát lặp (lần khởi chạy kế tiếp)", variable=self.loop).pack(side="right")

        seek_row = ttk.Frame(card, style="Card.TFrame")
        seek_row.pack(fill="x")
        ttk.Label(seek_row, text="Tua đến (giây)", style="Card.TLabel").pack(side="left", padx=(0, 8))
        self.scale = ttk.Scale(seek_row, from_=0, to=max(0, math.ceil(self.duration or 1)-1),
                               variable=self.offset_slider, command=self.slider_changed)
        self.scale.pack(side="left", fill="x", expand=True, padx=(0, 8))
        ttk.Entry(seek_row, textvariable=self.offset_text, width=8).pack(side="left", padx=(0, 8))
        self.seek_button = self.button(seek_row, "Tua", self.seek)
        if not self.duration:
            self.scale.configure(state="disabled")
            self.seek_button.configure(state="disabled")
        ttk.Label(card, textvariable=self.summary, style="Card.TLabel",
                  wraplength=850).pack(anchor="w", pady=(6, 0))
        self.sync_session()

        log_card = ttk.Frame(main, style="Card.TFrame", padding=12)
        log_card.pack(fill="both", expand=True, pady=(10, 0))
        header = ttk.Frame(log_card, style="Card.TFrame")
        header.pack(fill="x", pady=(0, 6))
        ttk.Label(header, text="Nhật ký thực nghiệm", style="Section.TLabel").pack(side="left")
        ttk.Button(header, text="Xem log bag", command=lambda: self.read_log("bag")).pack(side="right")
        ttk.Button(header, text="Xem log pipeline", command=lambda: self.read_log("pipeline")).pack(side="right", padx=5)
        ttk.Button(header, text="Xóa nội dung", command=self.clear_log).pack(side="right")
        text_frame = ttk.Frame(log_card, style="Card.TFrame")
        text_frame.pack(fill="both", expand=True)
        self.log = tk.Text(text_frame, wrap="word", bg="#172638", fg="#dce8f3",
                           insertbackground="#ffffff", font=("Monospace", 10),
                           relief="flat", padx=10, pady=8, height=8, state="disabled")
        scroll = ttk.Scrollbar(text_frame, command=self.log.yview)
        self.log.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.log.pack(side="left", fill="both", expand=True)
        ttk.Label(main, textvariable=self.activity, wraplength=900).pack(anchor="w", pady=(6, 0))

    def card(self, parent, title):
        card = ttk.Frame(parent, style="Card.TFrame", padding=12)
        card.pack(fill="x", pady=(10, 0))
        ttk.Label(card, text=title, style="Section.TLabel").pack(anchor="w", pady=(0, 8))
        return card

    def button(self, parent, text, callback, style="TButton", managed=True):
        b = ttk.Button(parent, text=text, command=callback, style=style)
        b.pack(side="left", padx=(0, 6))
        if managed:
            self.controls.append(b)
        return b

    def slider_changed(self, value):
        self.offset_text.set(str(round(float(value))))

    def append(self, text):
        self.log.configure(state="normal")
        self.log.insert("end", text)
        self.log.see("end")
        self.log.configure(state="disabled")

    def clear_log(self):
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")

    def read_log(self, kind):
        path = ROOT / "logs/latest" / f"{kind}.log"
        try:
            with path.open(encoding="utf-8", errors="replace") as f:
                lines = deque(f, maxlen=100)
            self.append(f"\n===== {path.name} (100 dòng cuối) =====\n" + "".join(lines))
        except OSError as exc:
            self.append(f"\n[ERROR] Không đọc được {path}: {exc}\n")

    def refresh(self):
        choices = names()
        self.combo.configure(values=choices)
        if self.selection.get() not in choices:
            self.selection.set(choices[0] if choices else "")

    def sync_session(self):
        try:
            key = session()
            self.duration = read_duration(BAGS / key / "metadata.yaml")
        except (OSError, ValueError):
            key, self.duration = "Chưa có", None
        state = "normal" if self.duration else "disabled"
        self.scale.configure(to=max(0, math.ceil(self.duration or 1)-1), state=state)
        self.seek_button.configure(state=state)
        self.summary.set(f"Phiên gần nhất · {key} · {fmt_time(self.duration or 0)}")

    def start(self):
        if not self.selection.get():
            return messagebox.showerror("Rosbag", "Chép bag vào rosbags/ rồi bấm Quét lại.")
        self.run("start", self.rate.get(), "--loop" if self.loop.get() else "--once",
                 self.selection.get())

    def bag(self, *args):
        self.run("bag", *args)

    def seek(self):
        if not self.duration:
            return
        try:
            seconds = float(self.offset_text.get())
            if not math.isfinite(seconds) or not 0 <= seconds < self.duration:
                raise ValueError()
        except ValueError:
            messagebox.showerror("Vị trí không hợp lệ", f"Nhập số giây từ 0 đến dưới {self.duration:.2f}.")
            return
        self.bag("seek", str(seconds))

    def restart(self):
        if messagebox.askyesno("Phát lại", "Tua về đầu có thể làm đồng hồ ROS và TF nhảy ngược. Tiếp tục?"):
            self.bag("restart")

    def run(self, *args):
        if self.busy:
            return
        if not MANAGER.is_file():
            self.activity.set(f"Không tìm thấy {MANAGER}. Hãy đặt file dashboard trong dự án.")
            return
        self.busy = True
        for b in self.controls:
            b.configure(state="disabled")
        self.activity.set("Đang thực hiện: " + " ".join(args))
        self.append("\n$ ./tlr.sh " + " ".join(args) + "\n")
        threading.Thread(target=self.worker, args=(args,), daemon=True).start()

    def worker(self, args):
        lines = []
        try:
            with subprocess.Popen(command_args(*args), cwd=ROOT,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  text=True, encoding="utf-8", errors="replace", bufsize=1) as p:
                assert p.stdout is not None
                for line in p.stdout:
                    lines.append(line)
                    self.events.put(("line", line))
                code = p.wait()
        except OSError as exc:
            lines.append(str(exc))
            self.events.put(("line", str(exc) + "\n"))
            code = 1
        self.events.put(("done", args, code, "".join(lines)))

    def finished(self, args, code, output):
        self.busy = False
        for b in self.controls:
            b.configure(state="normal")
        self.sync_session()
        if code == 0 and args[0] == "start":
            self.offset_slider.set(0)
            self.offset_text.set("0")
        self.activity.set(("Hoàn thành: " if code == 0 else f"Lỗi (exit {code}): ") + " ".join(args))
        if code != 0:
            self.append(f"[ERROR] Exit code {code}. Kiểm tra log.\n")
            if args[0] in ("start", "stop", "status"):
                self.system.set("Cần kiểm tra lại")
            elif args[0] == "bag":
                self.playback.set("Cần kiểm tra lại")
            return
        if args[0] == "start":
            self.system.set("Đã khởi chạy · có clock")
            self.playback.set(f"Đã khởi chạy {args[1]}x")
        elif args[0] == "stop":
            self.system.set("Đã dừng")
            self.playback.set("Đã dừng")
        elif args[0] == "status":
            container_lines = [l for l in output.splitlines() if l.rstrip().endswith("traffic_light_dev")]
            if any(" Up " in l for l in container_lines):
                if "/traffic_light_fine_detector" in output:
                    self.system.set("Container và node đang chạy")
                else:
                    self.system.set("Container đang chạy · chưa xác nhận node")
                self.playback.set("Có player" if "/rosbag2_player" in output else "Chưa thấy player")
            else:
                self.system.set("Container đã dừng / chưa tạo")
                self.playback.set("Đã dừng / chưa tạo")
        elif args[0] == "bag":
            action = args[1]
            labels = {"pause": "Đã tạm dừng", "resume": "Đã yêu cầu tiếp tục",
                      "restart": "Đã tua về đầu và tiếp tục", "step": "Đã phát message kế"}
            if action == "rate":
                self.playback.set(f"Đã đặt {args[2]}x")
            elif action == "seek":
                self.playback.set(f"Tua đến {args[2]} s · tạm dừng")
            elif action == "status":
                paused = re.search(r"paused\s*=\s*(True|False)", output)
                rate = re.search(r"rate\s*=\s*([\d.]+)", output)
                if paused or rate:
                    state = "Tạm dừng" if paused and paused.group(1) == "True" else "Đang phát" if paused else ""
                    self.playback.set(" · ".join(filter(None, (state, f"{rate.group(1)}x" if rate else ""))))
                else:
                    self.playback.set("Đã đọc status · xem nhật ký")
            else:
                self.playback.set(labels.get(action, "Đã gửi lệnh"))

    def pump(self):
        while True:
            try:
                event = self.events.get_nowait()
            except queue.Empty:
                break
            if event[0] == "line":
                self.append(event[1])
            else:
                self.finished(*event[1:])
        if self.viewer is not None and self.viewer.poll() is not None:
            code = self.viewer.returncode
            self.viewer = None
            self.append(f"\n[RViz2] Đã thoát (exit {code}).\n")
        self.root.after(100, self.pump)

    def open_viewer(self):
        if self.busy:
            messagebox.showinfo("RViz2", "Đợi lệnh hệ thống hiện tại hoàn thành.")
            return
        if self.viewer is not None and self.viewer.poll() is None:
            messagebox.showinfo("RViz2", "RViz2 đang chạy.")
            return
        if not MANAGER.is_file():
            messagebox.showerror("RViz2", "Không tìm thấy tlr.sh.")
            return
        try:
            self.viewer = subprocess.Popen(command_args("viz"), cwd=ROOT)
            self.append("\n[RViz2] Đang mở cửa sổ riêng. Log RViz2 xem tại terminal khởi chạy Dashboard.\n")
        except OSError as exc:
            messagebox.showerror("RViz2", str(exc))

    def close(self):
        if self.busy:
            messagebox.showinfo("Đang xử lý", "Đợi lệnh đang chạy kết thúc trước khi đóng Dashboard.")
            return
        if messagebox.askyesno("Thoát Dashboard", "Đóng Dashboard không tự dừng Docker/rosbag. Bạn có muốn thoát?"):
            self.root.destroy()


def main():
    root = tk.Tk()
    Dashboard(root)
    root.mainloop()


if __name__ == "__main__":
    main()
