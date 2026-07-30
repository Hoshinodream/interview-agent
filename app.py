import customtkinter as ctk
import tkinter.filedialog as fd
import os, json, threading, queue, time, shutil

from react_agent import run_turn_stream, build_system_prompt
from openai import OpenAI

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
PREPARED_DIR = os.path.join(BASE_DIR, "prepared")
HISTORY_DIR = os.path.join(BASE_DIR, "history")

ctk.set_appearance_mode("light")
ctk.set_default_color_theme("blue")

C_BG   = "#F0F9FF"
C_PANEL = "#0C4A6E"
C_PANEL_LABEL = "#B8DFF5"
C_ACCENT = "#0891B2"
C_HOVER  = "#0E7490"
C_BTN_SEC = "#3B697D"
C_SEP = "#1D5C7A"
C_CHAT = "#FFFFFF"
C_TEXT = "#164E63"
C_USER = "#0284C7"
C_AGENT = "#164E63"
C_OK  = "#4ADE80"
C_WARN = "#EA580C"
C_ERR = "#DC2626"
C_SEP_LINE = "#BAE6FD"


class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("面试模拟助手")
        self.geometry("1100x700")
        self.minsize(900, 550)
        self.configure(fg_color=C_BG)

        self.messages = []
        self.event_queue = queue.Queue()
        self.agent_running = False
        self.cancel_flag = threading.Event()
        self.stream_buffer = ""

        self._load_config()
        os.makedirs(PREPARED_DIR, exist_ok=True)
        os.makedirs(HISTORY_DIR, exist_ok=True)
        self._build_ui()
        self._load_prepared_count()
        self.after(100, self._check_queue)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    # ═══ Config ═══════════════════════════════════════

    def _load_config(self):
        self.saved_api_key = ""
        self.saved_scene = ""
        self.saved_difficulty = "Agent自适应"
        if os.path.exists(CONFIG_PATH):
            try:
                with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                    c = json.load(f)
                self.saved_api_key = c.get("api_key", "")
                self.saved_scene = c.get("scene", "")
                self.saved_difficulty = c.get("difficulty", "Agent自适应")
            except Exception:
                pass

    def _save_config(self):
        try:
            with open(CONFIG_PATH, "w", encoding="utf-8") as f:
                json.dump({
                    "api_key": self.api_key_entry.get(),
                    "scene": self.scene_input.get("1.0", "end-1c").strip(),
                    "difficulty": self.diff_var.get()
                }, f, indent=2, ensure_ascii=False)
        except Exception:
            pass

    # ═══ UI Build ═════════════════════════════════════

    def _build_ui(self):
        self.grid_columnconfigure(0, weight=0, minsize=225)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self._build_left()
        self._build_right()

    def _build_left(self):
        left = ctk.CTkFrame(self, fg_color=C_PANEL, corner_radius=0)
        left.grid(row=0, column=0, sticky="nsew")
        left.grid_rowconfigure(10, weight=1)
        p = {"padx": 14, "pady": 4}

        ctk.CTkLabel(left, text="面试模拟助手", font=("Microsoft YaHei", 16, "bold"),
                      text_color="white").pack(padx=14, pady=(18, 22))

        ctk.CTkLabel(left, text="API Key", font=("Microsoft YaHei", 10),
                      text_color=C_PANEL_LABEL, anchor="w").pack(fill="x", **p)
        self.api_key_entry = ctk.CTkEntry(left, show="*", height=30, fg_color="white",
                                           text_color=C_TEXT, placeholder_text="sk-...")
        self.api_key_entry.pack(fill="x", **p)
        self.api_key_entry.insert(0, self.saved_api_key)
        self.api_key_entry.bind("<KeyRelease>", lambda e: self._save_config())

        ctk.CTkLabel(left, text="面试场景", font=("Microsoft YaHei", 10),
                      text_color=C_PANEL_LABEL, anchor="w").pack(fill="x", **p)
        self.scene_input = ctk.CTkTextbox(left, height=56, fg_color="white",
                                           text_color=C_TEXT, border_color=C_SEP, border_width=1,
                                           font=("Microsoft YaHei", 11))
        self.scene_input.pack(fill="x", **p)
        self.scene_input.insert("1.0", self.saved_scene)
        self.scene_input._textbox.bind("<KeyRelease>", lambda e: self._save_config())
        ctk.CTkLabel(left, text="如: 去阿里 P6 后端 / 浙大 CS 考研复试",
                      font=("Microsoft YaHei", 9),
                      text_color="#8BC4E0", anchor="w").pack(fill="x", padx=14, pady=(0,6))

        ctk.CTkLabel(left, text="难度", font=("Microsoft YaHei", 10),
                      text_color=C_PANEL_LABEL, anchor="w").pack(fill="x", **p)
        self.diff_var = ctk.StringVar(value=self.saved_difficulty)
        ctk.CTkOptionMenu(left, variable=self.diff_var,
                           values=["初级", "中级", "高级", "Agent自适应"],
                           fg_color=C_ACCENT, button_color=C_HOVER).pack(fill="x", **p)
        self.diff_var.trace_add("write", lambda *a: self._save_config())

        ctk.CTkFrame(left, height=1, fg_color=C_SEP).pack(fill="x", padx=14, pady=14)

        ctk.CTkButton(left, text="上传资料", command=self._upload_file,
                       fg_color=C_ACCENT, hover_color=C_HOVER, height=32).pack(fill="x", **p)
        ctk.CTkButton(left, text="打开文稿", command=self._open_prepared,
                       fg_color=C_BTN_SEC, hover_color="#2D5468", height=32).pack(fill="x", **p)
        ctk.CTkButton(left, text="历史会话", command=self._show_history_dialog,
                       fg_color=C_BTN_SEC, hover_color="#2D5468", height=32).pack(fill="x", **p)

        ctk.CTkFrame(left, height=1, fg_color=C_SEP).pack(fill="x", padx=14, pady=14)

        ctk.CTkButton(left, text="重置数据", command=self._reset_data,
                       fg_color=C_WARN, hover_color="#C2410C", height=32).pack(fill="x", **p)
        ctk.CTkButton(left, text="卸载项目", command=self._uninstall,
                       fg_color=C_ERR, hover_color="#B91C1C", height=32).pack(fill="x", **p)

        self.status_label = ctk.CTkLabel(left, text="就绪", font=("Microsoft YaHei", 12),
                                          text_color=C_OK, anchor="w")
        self.status_label.pack(fill="x", side="bottom", **p)
        self.prepared_label = ctk.CTkLabel(left, text="", font=("Microsoft YaHei", 11),
                                            text_color=C_PANEL_LABEL, anchor="w")
        self.prepared_label.pack(fill="x", side="bottom", **p)

    def _build_right(self):
        right = ctk.CTkFrame(self, fg_color=C_BG, corner_radius=0)
        right.grid(row=0, column=1, sticky="nsew")
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(0, weight=1)
        right.grid_rowconfigure(1, weight=0, minsize=90)

        # --- chat ---
        self.chat_box = ctk.CTkTextbox(right, fg_color=C_CHAT, text_color=C_TEXT,
                                        font=("Microsoft YaHei", 12), wrap="word",
                                        border_width=0)
        self.chat_box.grid(row=0, column=0, sticky="nsew", padx=8, pady=(8,0))
        self._setup_chat_readonly()
        self._write_welcome()

        # --- input area ---
        bot = ctk.CTkFrame(right, fg_color="transparent", height=90)
        bot.grid(row=1, column=0, sticky="nsew", padx=8, pady=(4,8))
        bot.grid_columnconfigure(0, weight=1)

        self.input_text = ctk.CTkTextbox(bot, height=50, fg_color=C_CHAT, text_color=C_TEXT,
                                          border_color="#94A3B8", border_width=1,
                                          font=("Microsoft YaHei", 12))
        self.input_text.grid(row=0, column=0, sticky="ew", padx=(0,6))
        self.input_text.bind("<Control-Return>", lambda e: self._send())

        ctk.CTkLabel(bot, text="Ctrl+Enter 发送", font=("Microsoft YaHei", 9),
                      text_color="#94A3B8", anchor="w").grid(row=1, column=0, sticky="w", padx=(2,0))

        btnf = ctk.CTkFrame(bot, fg_color="transparent")
        btnf.grid(row=0, column=1, rowspan=2, sticky="n")
        self.start_btn = ctk.CTkButton(btnf, text="开始模拟", command=self._start_interview,
                                        fg_color=C_ACCENT, hover_color=C_HOVER,
                                        height=32, width=100)
        self.start_btn.pack(pady=(0,4))
        self.send_btn = ctk.CTkButton(btnf, text="发送", command=self._send,
                                       fg_color=C_ACCENT, hover_color=C_HOVER,
                                       height=32, width=100)
        self.send_btn.pack(pady=(0,4))
        self.cancel_btn = ctk.CTkButton(btnf, text="取消", command=self._cancel_agent,
                                         fg_color=C_WARN, hover_color="#C2410C",
                                         height=32, width=100)
        self.cancel_btn.pack(pady=(0,4))
        self.end_btn = ctk.CTkButton(btnf, text="结束模拟", command=self._end_interview,
                                      fg_color=C_ERR, hover_color="#B91C1C",
                                      height=32, width=100)
        self.end_btn.pack()

    # ═══ Chat ReadOnly + Welcome ═══════════════════════

    def _setup_chat_readonly(self):
        tb = self.chat_box._textbox

        def _block(e):
            if e.state & 0x4:
                return
            if e.keysym in ("Up","Down","Left","Right","Home","End","Prior","Next"):
                return
            if e.keysym in ("BackSpace", "Delete", "Return", "Tab", "space", "Paste"):
                return "break"
            if len(e.keysym) == 1:
                return "break"

        tb.bind("<Key>", _block)
        tb.bind("<Control-c>", lambda e: tb.event_generate("<<Copy>>"))
        tb.bind("<Control-a>", lambda e: tb.tag_add("sel", "1.0", "end"))
        self.chat_box.configure(state="normal")

    def _write_welcome(self):
        self.chat_box.insert("end", "面试模拟助手\n\n", "welcome")
        self.chat_box.insert("end", "1. 输入 API Key，填写面试场景\n")
        self.chat_box.insert("end", "2. 选择难度，点击「开始模拟」\n")
        self.chat_box.insert("end", "3. Agent 自动搜索 + 出题 + 点评\n")

    # ═══ Chat Display ══════════════════════════════════

    def add_message(self, role, text):
        self.chat_box.configure(state="normal")
        self.chat_box.insert("end", "\n")
        self.chat_box.insert("end", "─" * 50 + "\n", "sep")
        if role == "user":
            self.chat_box.insert("end", "你\n", "user_header")
            self.chat_box.insert("end", f"{text}\n", "user")
        else:
            self.chat_box.insert("end", "Agent\n", "agent_header")
            self.chat_box.insert("end", f"{text}\n", "agent")
        self.chat_box.configure(state="normal")
        self._scroll_bottom()

    def _scroll_bottom(self):
        self.chat_box._textbox.see("end")
        self.update_idletasks()

    def set_status(self, text, color=C_OK):
        self.status_label.configure(text=text, text_color=color)

    def clear_chat(self):
        self.chat_box.delete("1.0", "end")
        self._write_welcome()

    # ═══ File Upload ═══════════════════════════════════

    def _load_prepared_count(self):
        try:
            files = [f for f in os.listdir(PREPARED_DIR) if f.endswith(".txt")]
            if files:
                names = ", ".join(f[:15] for f in files[:3])
                extra = f" +{len(files)-3}" if len(files) > 3 else ""
                self.prepared_label.configure(text=f"文稿: {names}{extra}")
            else:
                self.prepared_label.configure(text="")
        except Exception:
            self.prepared_label.configure(text="")

    def _upload_file(self):
        path = fd.askopenfilename(title="选择文件",
                                   filetypes=[("文本", "*.txt *.md *.py *.json *.csv"), ("*", "*.*")])
        if not path:
            return
        api_key = self.api_key_entry.get().strip()
        if not api_key:
            self.set_status("请先输入 API Key", C_ERR)
            return
        self.set_status("总结资料...", C_WARN)
        self.update_idletasks()

        def task():
            try:
                with open(path, "r", encoding="utf-8", errors="replace") as f:
                    content = f.read(5000)
                client = OpenAI(api_key=api_key, base_url="https://api.deepseek.com")
                resp = client.chat.completions.create(model="deepseek-v4-flash", messages=[
                    {"role": "system", "content": "总结要点，中文输出，简洁扼要。"},
                    {"role": "user", "content": content}])
                summary = resp.choices[0].message.content
                base = os.path.splitext(os.path.basename(path))[0]
                with open(os.path.join(PREPARED_DIR, f"{base}.txt"), "w", encoding="utf-8") as fh:
                    fh.write(f"文件: {path}\n\n摘要:\n{summary}")
                self.event_queue.put({"type": "upload_done", "name": base})
            except Exception as e:
                self.event_queue.put({"type": "err", "msg": f"上传失败: {e}"})

        threading.Thread(target=task, daemon=True).start()

    def _open_prepared(self):
        if os.path.exists(PREPARED_DIR):
            os.startfile(PREPARED_DIR)

    # ═══ Agent Runner ══════════════════════════════════

    def _get_api_key(self):
        key = self.api_key_entry.get().strip()
        if not key:
            self.set_status("请先输入 API Key", C_ERR)
        return key

    def _start_interview(self):
        api_key = self._get_api_key()
        if not api_key:
            return
        self._save_config()
        self.clear_chat()
        scene = self.scene_input.get("1.0", "end-1c").strip()
        difficulty = self.diff_var.get()

        pm = ""
        try:
            files = [f for f in os.listdir(PREPARED_DIR) if f.endswith(".txt")]
            if files:
                snips = []
                for fn in files[:3]:
                    with open(os.path.join(PREPARED_DIR, fn), "r", encoding="utf-8") as fh:
                        snips.append(f"--- {fn} ---\n{fh.read(800)}")
                pm = "\n\n".join(snips)
        except Exception:
            pass

        system = build_system_prompt(scene_description=scene, difficulty=difficulty,
                                      prepared_materials=pm)
        self.messages = [{"role": "system", "content": system}]
        self._agent_start()

    def _agent_start(self, user_input=""):
        api_key = self.api_key_entry.get().strip()
        self.agent_running = True
        self.cancel_flag.clear()
        self.stream_buffer = ""
        self.set_status("思考中...", C_WARN)
        self.start_btn.configure(state="disabled", text="面试中")
        self.send_btn.configure(state="disabled", text="等待...")

        msgs = list(self.messages)

        def run():
            try:
                for evt in run_turn_stream(api_key, msgs, user_input, cancel_flag=self.cancel_flag):
                    self.event_queue.put(evt)
            except Exception as e:
                self.event_queue.put({"type": "error", "content": f"异常: {e}"})
            self.event_queue.put({"type": "turn_done"})

        threading.Thread(target=run, daemon=True).start()
        self.after(50, self._check_queue)

    def _cancel_agent(self):
        if not self.agent_running:
            return
        self.cancel_flag.set()
        self.set_status("已取消", C_WARN)
        self.add_message("assistant", "[已取消当前操作]")

    def _check_queue(self):
        try:
            while True:
                event = self.event_queue.get_nowait()
                self._handle_event(event)
        except queue.Empty:
            pass
        if self.agent_running:
            self.after(60, self._check_queue)

    def _handle_event(self, event):
        t = event.get("type")
        if t == "stream_start":
            pass
        elif t == "chunk":
            self.stream_buffer += event["content"]
            self._update_streaming_display()
        elif t == "stream_end":
            pass
        elif t == "step":
            self._scroll_bottom()
        elif t == "text":
            self._finalize_streaming(event["content"])
        elif t == "answer":
            self._finalize_streaming(event["content"])
        elif t == "error":
            self._finalize_streaming(f"[错误: {event['content']}]")
            self.set_status("出错", C_ERR)
        elif t == "cancelled":
            self.chat_box.configure(state="normal")
            if hasattr(self, '_stream_pos'):
                self.chat_box.delete(self._stream_pos, "end-1c")
                self.chat_box.insert(self._stream_pos, "[已取消]")
                delattr(self, '_stream_pos')
            self.chat_box.configure(state="normal")
        elif t == "max_steps":
            self.add_message("assistant", "已达最大步数，可继续或结束。")
        elif t == "done":
            self.messages = event.get("messages", self.messages)
        elif t == "turn_done":
            self.agent_running = False
            self.set_status("就绪")
            self.start_btn.configure(state="normal", text="开始模拟")
            self.send_btn.configure(state="normal", text="发送")
            if getattr(self, '_pending_save', False):
                self._save_to_history()
                self._pending_save = False
        elif t == "err":
            self.add_message("assistant", f"错误: {event['msg']}")
            self.set_status("出错", C_ERR)
        elif t == "upload_done":
            self.set_status("资料已保存")
            self.add_message("assistant", f"资料 '{event['name']}' 已总结保存，面试时将自动引用。")
            self._load_prepared_count()

    def _update_streaming_display(self):
        self.chat_box.configure(state="normal")
        if not hasattr(self, '_stream_pos'):
            self.chat_box.insert("end", "\n")
            self.chat_box.insert("end", "─" * 50 + "\n", "sep")
            self.chat_box.insert("end", "Agent\n", "agent_header")
            self._stream_pos = self.chat_box.index("end-1c")
            self.chat_box.insert("end", "\n")
        self.chat_box.delete(self._stream_pos, "end-1c")
        display = self.stream_buffer[:800]
        if len(self.stream_buffer) > 800:
            display += "..."
        self.chat_box.insert(self._stream_pos, display)
        self.chat_box.insert("end", "\n")
        self.chat_box.configure(state="normal")
        self._scroll_bottom()

    def _finalize_streaming(self, content=None):
        self.chat_box.configure(state="normal")
        if hasattr(self, '_stream_pos'):
            self.chat_box.delete(self._stream_pos, "end-1c")
            delattr(self, '_stream_pos')
        if content:
            self.chat_box.insert("end-1c", content)
        self.chat_box.configure(state="normal")
        self._scroll_bottom()
        self.stream_buffer = ""

    # ═══ Send / End ═══════════════════════════════════

    def _send(self):
        if self.agent_running:
            return
        text = self.input_text.get("1.0", "end-1c").strip()
        if not text:
            return
        self.input_text.delete("1.0", "end")
        if not self.messages:
            self.add_message("assistant", "请先点击「开始模拟」。")
            return
        self.add_message("user", text)
        self._agent_start(text)

    def _end_interview(self):
        if self.agent_running:
            return
        if not self.messages:
            return
        self.add_message("user", "请给我面试综合评价。")
        self._pending_save = True
        self._agent_start("请根据之前的问答，给出综合评价、优点和改进建议。")
        self.messages = []

    def _on_close(self):
        try:
            if self.messages and len(self.messages) > 1:
                self._save_to_history()
        except Exception:
            pass
        self.destroy()

    # ═══ History ═══════════════════════════════════════

    def _save_to_history(self):
        if not self.messages or len(self.messages) < 2:
            return
        timestamp = time.strftime("%Y-%m-%d_%H-%M")
        filename = f"{timestamp}.json"
        path = os.path.join(HISTORY_DIR, filename)
        scene = self.scene_input.get("1.0", "end-1c").strip()
        difficulty = self.diff_var.get()
        preview = ""
        for m in self.messages:
            if m["role"] == "assistant":
                preview = m["content"][:60].replace("\n", " ")
                break
        data = {
            "scene": scene, "difficulty": difficulty,
            "date": time.strftime("%Y-%m-%d %H:%M"),
            "preview": preview,
            "message_count": len([m for m in self.messages if m["role"] != "system"]),
            "messages": self.messages
        }
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        # keep only the latest 50 history files
        all_files = sorted(
            [f for f in os.listdir(HISTORY_DIR) if f.endswith(".json")],
            reverse=True
        )
        for old in all_files[50:]:
            try:
                os.remove(os.path.join(HISTORY_DIR, old))
            except Exception:
                pass

    def _show_history_dialog(self):
        files = sorted(
            [f for f in os.listdir(HISTORY_DIR) if f.endswith(".json")],
            reverse=True
        )
        if not files:
            self._info_box("历史会话", "暂无历史记录。")
            return
        dlg = ctk.CTkToplevel(self)
        dlg.title("历史会话")
        dlg.transient(self)
        dlg.grab_set()
        self._center(dlg, 480, 420)
        frame = ctk.CTkScrollableFrame(dlg, fg_color="transparent")
        frame.pack(fill="both", expand=True, padx=12, pady=12)
        for fn in files:
            try:
                with open(os.path.join(HISTORY_DIR, fn), "r", encoding="utf-8") as f:
                    d = json.load(f)
            except Exception:
                continue
            row = ctk.CTkFrame(frame, fg_color=C_CHAT, corner_radius=8,
                               border_color=C_SEP_LINE, border_width=1)
            row.pack(fill="x", pady=4)
            ctk.CTkLabel(row, text=d.get("scene","无场景"),
                          font=("Microsoft YaHei", 12, "bold"),
                          text_color=C_TEXT, anchor="w").pack(fill="x", padx=12, pady=(10,0))
            ctk.CTkLabel(row, text=f"{d.get('date','')} · {d.get('difficulty','')} · {d.get('message_count',0)}轮",
                          font=("Microsoft YaHei", 10), text_color="#64748B", anchor="w").pack(fill="x", padx=12, pady=(2,6))
            preview = d.get("preview", "")[:80]
            if preview:
                ctk.CTkLabel(row, text=preview, font=("Microsoft YaHei", 10),
                              text_color="#64748B", anchor="w", wraplength=400).pack(fill="x", padx=12, pady=(0,4))
            btns = ctk.CTkFrame(row, fg_color="transparent")
            btns.pack(fill="x", padx=12, pady=(4,10))
            ctk.CTkButton(btns, text="加载", width=60, height=26,
                           fg_color=C_ACCENT, hover_color=C_HOVER,
                           command=lambda f=fn: self._load_history(f, dlg)).pack(side="left", padx=(0,6))
            ctk.CTkButton(btns, text="删除", width=60, height=26,
                           fg_color=C_ERR, hover_color="#B91C1C",
                           command=lambda f=fn: self._delete_history(f, dlg)).pack(side="left")

    def _load_history(self, filename, dialog):
        path = os.path.join(HISTORY_DIR, filename)
        try:
            with open(path, "r", encoding="utf-8") as f:
                d = json.load(f)
        except Exception:
            return
        dialog.destroy()
        self.messages = d.get("messages", [])
        self.scene_input.delete("1.0", "end")
        self.scene_input.insert("1.0", d.get("scene", ""))
        self.diff_var.set(d.get("difficulty", "Agent自适应"))
        self._save_config()
        self.clear_chat()
        for m in self.messages:
            if m["role"] == "user":
                self.add_message("user", m["content"])
            elif m["role"] == "assistant":
                self.add_message("assistant", m["content"])
        self.add_message("assistant", "已加载历史会话。你可以继续回答问题或结束面试。")

    def _delete_history(self, filename, dialog):
        path = os.path.join(HISTORY_DIR, filename)
        if os.path.exists(path):
            os.remove(path)
        dialog.destroy()
        self._show_history_dialog()

    # ═══ Reset & Uninstall ════════════════════════════

    def _reset_data(self):
        if not self._confirm_dialog("重置", "将清空配置、文稿和历史记录，确定？"):
            return
        self.messages = []
        self.clear_chat()
        if os.path.exists(CONFIG_PATH):
            os.remove(CONFIG_PATH)
        if os.path.exists(PREPARED_DIR):
            shutil.rmtree(PREPARED_DIR)
            os.makedirs(PREPARED_DIR)
        if os.path.exists(HISTORY_DIR):
            shutil.rmtree(HISTORY_DIR)
            os.makedirs(HISTORY_DIR)
        self.saved_api_key = ""
        self.saved_scene = ""
        self.saved_difficulty = "Agent自适应"
        self.api_key_entry.delete(0, "end")
        self.scene_input.delete("1.0", "end")
        self.diff_var.set("Agent自适应")
        self.prepared_label.configure(text="")
        self.set_status("已重置")

    def _uninstall(self):
        if not self._confirm_dialog("卸载",
                "将在项目目录生成 uninstall.bat 并关闭。\n双击运行后输入 YES，即删除整个项目文件夹。"):
            return
        up = os.path.join(BASE_DIR, "uninstall.bat")
        with open(up, "w", encoding="utf-8") as f:
            f.write(f"""@echo off
chcp 65001 >nul
title Uninstall
echo 即将删除: {BASE_DIR}
set /p c="输入 YES 确认: "
if /i not "%c%"=="YES" (echo 已取消 & pause & exit /b)
cd /d "%TEMP%" & timeout /t 2 /nobreak >nul
rmdir /s /q "{BASE_DIR}" & echo 完成！ & pause
""")
        self._info_box("卸载", f"脚本已生成。\n\n{up}")
        self.after(500, self.destroy)

    # ═══ Dialogs ═══════════════════════════════════════

    def _center(self, win, w, h):
        x = self.winfo_x() + (self.winfo_width() - w) // 2
        y = self.winfo_y() + (self.winfo_height() - h) // 2
        win.geometry(f"{w}x{h}+{x}+{y}")

    def _confirm_dialog(self, title, msg):
        dlg = ctk.CTkToplevel(self)
        dlg.title(title)
        dlg.transient(self)
        dlg.grab_set()
        self._center(dlg, 360, 160)
        ctk.CTkLabel(dlg, text=msg, wraplength=320, justify="left",
                      font=("Microsoft YaHei", 12)).pack(expand=True, padx=20, pady=(20,10))
        btnf = ctk.CTkFrame(dlg, fg_color="transparent")
        btnf.pack(pady=(0,20))
        result = [False]
        ctk.CTkButton(btnf, text="确认", command=lambda: (result.__setitem__(0, True), dlg.destroy()),
                       fg_color=C_ACCENT, hover_color=C_HOVER, height=32, width=90).pack(side="left", padx=(0,10))
        ctk.CTkButton(btnf, text="取消", command=dlg.destroy,
                       fg_color="#64748B", hover_color="#475569", height=32, width=90).pack(side="left")
        dlg.wait_window()
        return result[0]

    def _info_box(self, title, msg):
        dlg = ctk.CTkToplevel(self)
        dlg.title(title)
        dlg.transient(self)
        dlg.grab_set()
        self._center(dlg, 400, 200)
        ctk.CTkLabel(dlg, text=msg, wraplength=360, justify="left",
                      font=("Microsoft YaHei", 12)).pack(expand=True, padx=20, pady=20)
        ctk.CTkButton(dlg, text="确定", command=dlg.destroy,
                       fg_color=C_ACCENT, hover_color=C_HOVER, height=32, width=80).pack(pady=(0,20))


if __name__ == "__main__":
    App().mainloop()
