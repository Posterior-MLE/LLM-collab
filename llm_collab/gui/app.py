"""Main application: startup flow, main UI, LLM integration."""

import tkinter as tk
from tkinter import messagebox

import database as db

from .conversation_panel import ConversationPanel
from .chat_view import ChatView
from .input_bar import InputBar


class App:
    def __init__(self, project=None, user=None, mode=None, sim=False):
        self.root = tk.Tk()
        self.root.title("LLM-Collab")
        self.root.geometry("960x640")
        self.root.minsize(700, 400)
        self.root.configure(bg="#EDEDED")

        # CLI args (skip interactive startup when provided)
        self.cli_project = project
        self.cli_user = user
        self.cli_mode = mode
        self.cli_sim = sim

        # State
        self.current_project = None
        self.current_user = None       # (id, name, role)
        self.current_conv_id = None
        self.chat_type = None          # 'group', 'private', 'llm'
        self.sim_mode = False
        self._sim_conv_ids = set()     # conversation IDs marked as simulator mode
        self.recipient = None          # for private sim: (id, name, role)
        self._agent_pending = 0        # count of parallel agent tasks in flight

        # Widgets
        self.conv_panel = None
        self.chat_view = None
        self.input_bar = None

        # Sim mode checkbox variable (set in _show_mode_selection)
        self.sim_var = None

    def run(self):
        self._show_startup()
        self.root.mainloop()

    # ── Startup flow ──

    def _show_startup(self):
        if self.cli_project:
            self._fast_track()
            return
        self._show_project_selection()

    def _fast_track(self):
        """Skip interactive selection using CLI args."""
        db.set_project(self.cli_project)
        db.init_db()
        db.seed_users()
        db.init_project_config()
        self.current_project = self.cli_project

        uname = self.cli_user
        user = db.get_user_by_name(uname) if uname else None
        if not user:
            users = db.get_users()
            user = users[0] if users else None
        if not user:
            return
        self.current_user = user

        self.sim_mode = self.cli_sim
        self._enter_mode(self.cli_mode or "llm")

    def _clear_root(self):
        for w in self.root.winfo_children():
            w.destroy()
        self.conv_panel = None
        self.chat_view = None
        self.input_bar = None

    def _centered_label(self, parent, text, size=16, bold=True, pady=(30, 4), color="#333"):
        f = ("Microsoft YaHei", size, "bold") if bold else ("Microsoft YaHei", size)
        tk.Label(parent, text=text, font=f, bg="#F5F5F5", fg=color).pack(pady=pady)

    def _back_button(self, parent, command, pady=(16, 0)):
        tk.Button(
            parent, text="← 返回", command=command,
            font=("Microsoft YaHei", 9), relief="flat",
            bg="#E0E0E0", fg="#555", activebackground="#D0D0D0",
            padx=16, pady=6, cursor="hand2",
        ).pack(pady=pady)

    # ── Project selection ──

    def _show_project_selection(self):
        self._clear_root()
        frame = tk.Frame(self.root, bg="#F5F5F5")
        frame.pack(fill="both", expand=True)

        self._centered_label(frame, "LLM-Collab", size=20, pady=(40, 2))
        self._centered_label(frame, "选择项目", size=12, bold=False, pady=(0, 20), color="#666")

        projects = db.list_projects()

        list_frame = tk.Frame(frame, bg="#F5F5F5")
        list_frame.pack(fill="both", expand=True, padx=80, pady=(0, 16))

        canvas = tk.Canvas(list_frame, bg="#F5F5F5", highlightthickness=0)
        scrollbar = tk.Scrollbar(list_frame, orient="vertical", command=canvas.yview)
        scroll_frame = tk.Frame(canvas, bg="#F5F5F5")

        scroll_frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=scroll_frame, anchor="nw")
        canvas.bind("<Configure>", lambda e: canvas.itemconfig(canvas.find_all()[0], width=e.width))
        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        for p in projects:
            desc = p.get("description", "")
            display = f"{p['name']}"
            if desc:
                display += f"\n  {desc}"
            btn = tk.Button(
                scroll_frame, text=display,
                font=("Microsoft YaHei", 11), relief="flat",
                bg="white", fg="#333", activebackground="#D0E4F7",
                justify="left", anchor="w", padx=20, pady=12,
                cursor="hand2",
                command=lambda pn=p["name"]: self._on_project_selected(pn),
            )
            btn.pack(fill="x", pady=3)

        if not projects:
            tk.Label(
                scroll_frame, text="暂无项目，请在下方创建",
                font=("Microsoft YaHei", 10), bg="#F5F5F5", fg="#999",
            ).pack(pady=20)

        # New project
        new_frame = tk.Frame(frame, bg="#F5F5F5")
        new_frame.pack(pady=(0, 30))
        tk.Label(
            new_frame, text="创建新项目:", font=("Microsoft YaHei", 9),
            bg="#F5F5F5", fg="#888",
        ).pack(side="left", padx=(0, 8))
        self.new_project_entry = tk.Entry(
            new_frame, font=("Microsoft YaHei", 10), width=22,
            relief="flat", highlightthickness=1, highlightbackground="#D0D0D0",
        )
        self.new_project_entry.pack(side="left", padx=(0, 6))
        self.new_project_entry.bind("<Return>", lambda e: self._on_new_project())
        tk.Button(
            new_frame, text="创建", command=self._on_new_project,
            font=("Microsoft YaHei", 9), relief="flat",
            bg="#4A90D9", fg="white", activebackground="#357ABD",
            padx=14, pady=4, cursor="hand2",
        ).pack(side="left")

    def _on_project_selected(self, name):
        db.set_project(name)
        db.init_db()
        db.seed_users()
        db.init_project_config()
        self.current_project = name
        self._show_user_selection()

    def _on_new_project(self):
        name = self.new_project_entry.get().strip()
        if not name:
            return
        if db.create_project(name):
            db.set_project(name)
            db.init_db()
            db.seed_users()
            db.init_project_config()
            self.current_project = name
            self._show_user_selection()
        else:
            messagebox.showwarning("创建失败", f"项目 '{name}' 已存在。")

    # ── User selection ──

    def _show_user_selection(self):
        self._clear_root()
        frame = tk.Frame(self.root, bg="#F5F5F5")
        frame.pack(fill="both", expand=True)

        self._centered_label(frame, f"项目: {self.current_project}", size=11, bold=False, pady=(30, 0), color="#888")
        self._centered_label(frame, "选择身份", size=16, pady=(2, 20))

        users = db.get_users()
        for u in users:
            uid, name, role = u
            admin = "  [管理员]" if db.is_admin(uid) else ""
            btn = tk.Button(
                frame, text=f"{name}  —  {role}{admin}",
                font=("Microsoft YaHei", 11), relief="flat",
                bg="white", fg="#333", activebackground="#D0E4F7",
                justify="center", padx=40, pady=12,
                cursor="hand2",
                command=lambda u=u: self._on_user_selected(u),
            )
            btn.pack(fill="x", padx=100, pady=4)

        self._back_button(frame, self._show_project_selection)

    def _on_user_selected(self, user):
        self.current_user = user
        self._show_mode_selection()

    # ── Mode selection ──

    def _show_mode_selection(self):
        self._clear_root()
        frame = tk.Frame(self.root, bg="#F5F5F5")
        frame.pack(fill="both", expand=True)

        uid, uname, urole = self.current_user
        self._centered_label(frame, f"{uname} ({urole})", size=11, bold=False, pady=(30, 0), color="#888")
        self._centered_label(frame, "选择交流模式", size=16, pady=(2, 20))

        modes = [
            ("群聊", "group", "项目全员自动参与，消息所有人可见"),
            ("私聊", "private", "一对一私密对话"),
            ("LLM 助手", "llm", "与项目专属 AI 对话"),
        ]

        for label, mode, desc in modes:
            btn = tk.Button(
                frame, text=f"{label}\n{desc}",
                font=("Microsoft YaHei", 10), relief="flat",
                bg="white", fg="#333", activebackground="#D0E4F7",
                justify="center", padx=50, pady=12,
                cursor="hand2",
                command=lambda m=mode: self._enter_mode(m),
            )
            btn.pack(fill="x", padx=100, pady=4)

        self.sim_var = tk.BooleanVar(value=False)
        cb = tk.Checkbutton(
            frame, text="模拟器模式 (LLM 扮演其他成员)", variable=self.sim_var,
            font=("Microsoft YaHei", 9), bg="#F5F5F5", fg="#666",
            activebackground="#F5F5F5", selectcolor="#F5F5F5",
            cursor="hand2",
        )
        cb.pack(pady=(16, 0))

        self._back_button(frame, self._show_user_selection, pady=(12, 0))

    def _enter_mode(self, mode):
        self.chat_type = mode
        if self.sim_var is not None:
            self.sim_mode = self.sim_var.get()

        if self.sim_mode:
            import os as _os
            from simulator.agent_executor import get_executor
            workspace_base = _os.path.join(_os.path.dirname(_os.path.dirname(__file__)), "projects", self.current_project)
            get_executor().set_workspace(workspace_base)

        uid, uname, urole = self.current_user

        if mode == "group":
            cid = db.get_or_create_group_chat(self.current_project)
            self.current_conv_id = cid
            self.recipient = None
            if self.sim_mode:
                self._sim_conv_ids.add(cid)
            self._build_main_ui()
            self._load_current_conversation()

        elif mode == "private":
            recipient = _pick_recipient_dialog(self)
            if recipient:
                self.recipient = recipient
                cid = db.get_or_create_private_chat(uid, recipient[0])
                self.current_conv_id = cid
                if self.sim_mode:
                    self._sim_conv_ids.add(cid)
                self._build_main_ui()
                self._load_current_conversation()
            else:
                self._show_mode_selection()

        elif mode == "llm":
            cid = db.get_or_create_llm_chat(uid)
            self.current_conv_id = cid
            self.recipient = None
            self._build_main_ui()
            self._load_current_conversation()

    # ── Main UI ──

    def _build_main_ui(self):
        self._clear_root()

        self.root.configure(bg="#EDEDED")

        # Use PanedWindow for resizable left/right split
        pane = tk.PanedWindow(self.root, orient="horizontal", bg="#D0D0D0", sashwidth=2)
        pane.pack(fill="both", expand=True)

        # Left: Conversation panel
        self.conv_panel = ConversationPanel(
            pane, on_select=self._on_conv_selected,
            current_user_id=self.current_user[0],
        )
        pane.add(self.conv_panel, width=240, minsize=180)

        # Right side
        right = tk.Frame(pane, bg="#F5F5F5")
        right.columnconfigure(0, weight=1)
        right.rowconfigure(0, weight=1)
        right.rowconfigure(1, weight=0)

        self.chat_view = ChatView(right)
        self.chat_view.on_contact_click = self._on_contact_clicked
        self.chat_view.grid(row=0, column=0, sticky="nsew")

        self.input_bar = InputBar(
            right, on_send=self._send_message, on_input=self._handle_command,
        )
        self.input_bar.grid(row=1, column=0, sticky="ew")

        pane.add(right, width=700, minsize=400)

        self.conv_panel.refresh(self.current_user[0])
        self.input_bar.focus()

    # ── Conversation switching ──

    def _on_conv_selected(self, conv_id):
        if conv_id is None:
            # Home button
            self._show_startup()
            return
        if conv_id == self.current_conv_id:
            return

        was_sim = self.sim_mode
        self.current_conv_id = conv_id
        self.sim_mode = conv_id in self._sim_conv_ids
        ct = db.get_conversation_chat_type(conv_id) or "private"
        self.chat_type = ct

        # Inherit sim_mode when switching to a private chat from sim context.
        # The conversation may not be in _sim_conv_ids if it was created
        # in non-sim mode (e.g. earlier session); user intent from sim context
        # takes priority — they can uncheck the box to opt out.
        if was_sim and ct == "private" and not self.sim_mode:
            self.sim_mode = True
            self._sim_conv_ids.add(conv_id)

        # For private chats, figure out the recipient
        if ct == "private":
            conv = db.get_conversation(conv_id)
            if conv:
                for pname, prole in conv["participants"]:
                    if pname != self.current_user[1]:
                        recipient = db.get_user_by_name(pname)
                        if recipient:
                            self.recipient = recipient
                            break

        self._load_current_conversation()

    def _load_current_conversation(self):
        if self.current_conv_id is None or self.chat_view is None:
            return
        ct = db.get_conversation_chat_type(self.current_conv_id) or "private"
        self.chat_type = ct
        conv = db.get_conversation(self.current_conv_id)
        title = conv["topic"] if conv else str(self.current_conv_id)
        self.chat_view.set_title(title, ct)
        self.chat_view.load_conversation(self.current_conv_id, self.current_user[0])

    # ── Send message ──

    def _send_message(self, content):
        if self.current_conv_id is None:
            return

        uid, uname, urole = self.current_user

        # Save + display immediately
        db.add_conversation_message(self.current_conv_id, uid, content)
        self.chat_view.add_message(uname, content, is_self=True)

        ct = self.chat_type or (db.get_conversation_chat_type(self.current_conv_id) or "private")

        if ct == "llm":
            self._trigger_llm_response(content)
        elif ct == "group" and self.sim_mode:
            self._trigger_group_sim()
        elif ct == "private" and self.sim_mode:
            self._trigger_private_sim()
        # else: plain group / private — no auto response

    def _handle_command(self, text):
        parts = text.split(maxsplit=1)
        cmd = parts[0].lower()
        args = parts[1] if len(parts) > 1 else ""

        # Save command input to conversation history
        cid = self.current_conv_id
        if cid:
            db.add_conversation_message(cid, self.current_user[0], text)
            self.chat_view.add_message(self.current_user[1], text, is_self=True)

        handlers = {
            "/exit":       lambda: self._show_startup(),
            "/sync":       self._cmd_sync,
            "/history":    self._load_current_conversation,
            "/ask":        lambda: self._cmd_ask(args) if args else self._show_usage("/ask <问题>"),
            "/send":       lambda: self._cmd_send(args) if args else self._show_usage("/send <消息>"),
            "/commit":     lambda: self._cmd_commit(args) if args else self._show_usage("/commit <内容>"),
            "/rag_mode":   lambda: self._cmd_rag_mode(args),
            "/graph":      self._cmd_graph,
            "/build_graph": self._cmd_build_graph,
            "/inbox":      self._cmd_inbox,
            "/kb":         self._cmd_kb,
            "/users":      self._cmd_users,
            "/members":    self._cmd_users,
            "/help":       self._cmd_help,
        }

        handler = handlers.get(cmd)
        if handler:
            handler()
        else:
            self._save_and_show(f"未知命令: {cmd}。输入 /help 查看可用命令。")

    def _save_and_show(self, text):
        """Persist a system-line message to DB and display it."""
        cid = self.current_conv_id
        if cid:
            db.add_conversation_message(cid, self.current_user[0], f"[SYS] {text}")
        self.chat_view.add_system_message(text)

    def _show_usage(self, hint):
        self._save_and_show(hint)

    # ── LLM triggers ──

    def _trigger_llm_response(self, user_message):
        import llm_client as llm
        from .worker import run_in_thread

        self.chat_view.show_thinking("LLM")
        self.input_bar.disable()

        system = (
            f'你是项目"{self.current_project}"的AI助手。'
            f'回答简洁、专业、有帮助。用中文回复。'
        )

        def on_done(reply):
            self.chat_view.hide_thinking()
            db.add_conversation_message(
                self.current_conv_id, self.current_user[0], f"[LLM] {reply}"
            )
            self.chat_view.add_message("LLM", reply, is_self=False)
            self.input_bar.enable()
            self.input_bar.focus()

        def on_error(exc):
            self.chat_view.hide_thinking()
            self._save_and_show(f"[ERROR] LLM 调用失败: {exc}")
            self.input_bar.enable()
            self.input_bar.focus()

        run_in_thread(
            llm.chat, args=(system, user_message),
            on_done=on_done, on_error=on_error, root=self.root,
        )

    def _trigger_group_sim(self):
        from simulator.simulation import simulate_responses, generate_agent_report
        from simulator.agent_executor import get_executor
        from simulator.characters import CHARACTERS
        from .worker import run_in_thread

        self.chat_view.show_thinking("组员")
        self.input_bar.disable()

        conv_id = self.current_conv_id
        msgs = db.get_conversation_messages(conv_id)
        history = [{"name": m[3], "message": m[1]} for m in msgs]
        last_content = msgs[-1][1] if msgs else ""

        # ── Stage 1: LLM call → display messages immediately ──
        def stage1():
            return simulate_responses(history, last_content)

        def stage1_done(responses):
            self.chat_view.hide_thinking()
            import rag_engine as rag

            agent_tasks = []  # (name, task_desc, persona)
            for r in responses:
                name = r.get("name", "")
                msg = r.get("message", "")
                if not name or not msg:
                    continue

                user = db.get_user_by_name(name)
                if user:
                    db.add_conversation_message(conv_id, user[0], msg)
                self.chat_view.add_message(name, msg, is_self=False)

                knowledge = r.get("knowledge")
                if knowledge and isinstance(knowledge, str) and knowledge.strip():
                    try:
                        rag.store_knowledge(knowledge, name, source_type="message")
                        self._save_and_show(f"[已自动存入知识库: {knowledge[:60]}...]")
                    except Exception as e:
                        self._save_and_show(f"[知识存储失败: {e}]")

                agent_task = r.get("agent_task")
                if agent_task and isinstance(agent_task, dict):
                    task_desc = agent_task.get("task", "")
                    if task_desc:
                        persona = CHARACTERS.get(name, {}).get("persona", "")
                        agent_tasks.append((name, task_desc, persona))
                        self._save_and_show(f"{name} 正在执行任务: {task_desc}")

            if agent_tasks:
                self.chat_view.show_thinking("Agent执行")
                self._agent_pending = len(agent_tasks)
                try:
                    stage2(agent_tasks)
                except Exception as e:
                    self.chat_view.hide_thinking()
                    self._save_and_show(f"[ERROR] Agent 启动失败: {e}")
                    self.input_bar.enable()
                    self.input_bar.focus()
            else:
                self.input_bar.enable()
                self.input_bar.focus()

        # ── Stage 2: Parallel agent execution → progressive display ──
        def stage2(agent_tasks):
            import threading as _threading

            def run_one(name, task_desc, persona):
                try:
                    task_result = get_executor().execute_task(name, task_desc)
                except Exception as e:
                    task_result = f"[Agent 执行失败: {e}]"
                try:
                    report = generate_agent_report(name, persona, task_desc, task_result, context=history)
                except Exception:
                    report = {"name": name, "message": f"任务执行完成。\n\n{task_result[:500]}", "knowledge": None}
                self.root.after(0, _on_agent_report, name, report)

            for name, task_desc, persona in agent_tasks:
                _threading.Thread(target=run_one, args=(name, task_desc, persona), daemon=True).start()

        def _on_agent_report(name, report):
            import rag_engine as rag

            report_msg = report.get("message", "")
            if report_msg:
                user = db.get_user_by_name(name)
                if user:
                    db.add_conversation_message(conv_id, user[0], report_msg)
                self.chat_view.add_message(name, report_msg, is_self=False)

                knowledge = report.get("knowledge")
                if knowledge and isinstance(knowledge, str) and knowledge.strip():
                    try:
                        rag.store_knowledge(knowledge, name, source_type="message")
                        self._save_and_show(f"[已自动存入知识库: {knowledge[:60]}...]")
                    except Exception as e:
                        self._save_and_show(f"[知识存储失败: {e}]")

            self._agent_pending -= 1
            if self._agent_pending <= 0:
                self.chat_view.hide_thinking()
                self.input_bar.enable()
                self.input_bar.focus()

        def stage1_error(exc):
            self.chat_view.hide_thinking()
            self._save_and_show(f"[ERROR] LLM 调用失败: {exc}")
            self.input_bar.enable()
            self.input_bar.focus()

        run_in_thread(
            stage1,
            on_done=stage1_done, on_error=stage1_error, root=self.root,
        )

    def _trigger_private_sim(self):
        from simulator.simulation import simulate_single_response, generate_agent_report
        from simulator.agent_executor import get_executor
        from simulator.characters import CHARACTERS
        from .worker import run_in_thread

        if not self.recipient:
            return

        char_name = self.recipient[1]
        char_info = CHARACTERS.get(char_name)
        if not char_info:
            return

        self.chat_view.show_thinking(char_name)
        self.input_bar.disable()

        conv_id = self.current_conv_id
        recipient_id = self.recipient[0]
        persona = char_info["persona"]

        # Build history from both group chat (shared context) and private chat
        private_msgs = db.get_conversation_messages(conv_id)
        group_cid = db.get_or_create_group_chat(self.current_project)
        group_msgs = db.get_conversation_messages(group_cid)
        # Merge, dedupe by message id, sort by timestamp
        seen = set()
        merged = []
        for m in group_msgs + private_msgs:
            if m[0] not in seen:
                seen.add(m[0])
                merged.append(m)
        merged.sort(key=lambda m: m[2])  # sort by created_at
        history = [{"name": m[3], "message": m[1]} for m in merged]
        last_content = private_msgs[-1][1] if private_msgs else ""

        # ── Stage 1: LLM call → display message immediately ──
        def stage1():
            return simulate_single_response(char_name, persona, history, last_content)

        def stage1_done(response):
            self.chat_view.hide_thinking()
            import rag_engine as rag

            if not response:
                self._save_and_show(f"[ERROR] {char_name} LLM 响应解析失败，请重试")
                self.input_bar.enable()
                self.input_bar.focus()
                return

            msg = response.get("message", "")
            if msg:
                db.add_conversation_message(conv_id, recipient_id, msg)
                self.chat_view.add_message(char_name, msg, is_self=False)

                knowledge = response.get("knowledge")
                if knowledge and isinstance(knowledge, str) and knowledge.strip():
                    try:
                        rag.store_knowledge(knowledge, char_name, source_type="message")
                        self._save_and_show(f"[已自动存入知识库: {knowledge[:60]}...]")
                    except Exception as e:
                        self._save_and_show(f"[知识存储失败: {e}]")

            agent_task = response.get("agent_task")
            if agent_task and isinstance(agent_task, dict):
                task_desc = agent_task.get("task", "")
                if task_desc:
                    self._save_and_show(f"{char_name} 正在执行任务: {task_desc}")
                    self.chat_view.show_thinking("Agent执行")
                    run_in_thread(
                        stage2, args=(char_name, persona, task_desc),
                        on_done=stage2_done, on_error=stage2_error, root=self.root,
                    )
                    return  # stage2 will re-enable input

            self.input_bar.enable()
            self.input_bar.focus()

        # ── Stage 2: Agent execution → display report ──
        def stage2(char_name, persona, task_desc):
            try:
                task_result = get_executor().execute_task(char_name, task_desc)
            except Exception as e:
                task_result = f"[Agent 执行失败: {e}]"

            try:
                report = generate_agent_report(char_name, persona, task_desc, task_result, context=history)
            except Exception:
                report = {"name": char_name, "message": f"任务执行完成。\n\n{task_result[:500]}", "knowledge": None}

            return report

        def stage2_done(report):
            self.chat_view.hide_thinking()
            import rag_engine as rag

            report_msg = report.get("message", "")
            if report_msg:
                db.add_conversation_message(conv_id, recipient_id, report_msg)
                self.chat_view.add_message(char_name, report_msg, is_self=False)

                knowledge = report.get("knowledge")
                if knowledge and isinstance(knowledge, str) and knowledge.strip():
                    try:
                        rag.store_knowledge(knowledge, char_name, source_type="message")
                        self._save_and_show(f"[已自动存入知识库: {knowledge[:60]}...]")
                    except Exception as e:
                        self._save_and_show(f"[知识存储失败: {e}]")

            self.input_bar.enable()
            self.input_bar.focus()

        def stage1_error(exc):
            self.chat_view.hide_thinking()
            self._save_and_show(f"[ERROR] LLM 调用失败: {exc}")
            self.input_bar.enable()
            self.input_bar.focus()

        def stage2_error(exc):
            self.chat_view.hide_thinking()
            self._save_and_show(f"[ERROR] Agent 执行失败: {exc}")
            self.input_bar.enable()
            self.input_bar.focus()

        run_in_thread(
            stage1,
            on_done=stage1_done, on_error=stage1_error, root=self.root,
        )

    # ── Slash commands ──

    def _cmd_sync(self):
        import rag_engine as rag
        from .worker import run_in_thread
        cid = self.current_conv_id
        uname = self.current_user[1]

        self.chat_view.show_thinking("同步")

        def on_done(result):
            self.chat_view.hide_thinking()
            if "error" in result:
                self._save_and_show(f"[ERROR] {result['error']}")
            elif "knowledge_id" in result:
                # Vector mode: single summary stored
                self._save_and_show(f"[OK] 已同步 (Knowledge ID: {result['knowledge_id']})")
                preview = result.get("summary", "")[:200]
                if preview:
                    self._save_and_show(f"摘要: {preview}...")
            else:
                # Graph mode: per-message sync
                self._save_and_show(result.get("message", "Sync complete."))
                if result.get("errors"):
                    for e in result["errors"]:
                        self._save_and_show(f"  [WARN] {e}")

        def on_error(exc):
            self.chat_view.hide_thinking()
            self._save_and_show(f"[ERROR] 同步失败: {exc}")

        run_in_thread(
            rag.sync_conversation_to_knowledge, args=(cid, uname),
            on_done=on_done, on_error=on_error, root=self.root,
        )

    def _cmd_ask(self, question):
        import rag_engine as rag
        import llm_client as llm
        from .worker import run_in_thread
        uname = self.current_user[1]
        uid = self.current_user[0]

        self.chat_view.show_thinking("知识库搜索")
        self.input_bar.disable()

        def on_done(result):
            self.chat_view.hide_thinking()
            self._save_and_show(f"[ASK] {question}")

            if result["found"]:
                # Answer bubble from knowledge base
                confidence_label = {"high": "高", "medium": "中", "low": "低"}
                conf_text = confidence_label.get(result.get("confidence", "medium"), "中")
                self._save_and_show(f"置信度: {conf_text} | 基于 {len(result.get('entries', []))} 条知识")

                answer = result.get("answer", "")
                if answer:
                    db.add_conversation_message(self.current_conv_id, uid, f"[KB] {answer}")
                    self.chat_view.add_message("知识库", answer, is_self=False)

                if result.get("missing_info"):
                    self._save_and_show(f"待补充: {result['missing_info']}")

                # Inline contact recommendations as clickable bubbles
                contacts = _normalize_contacts(result.get("suggested_contacts", []))
                if contacts:
                    self._show_contacts_inline(contacts)
                elif result.get("missing_info") and not contacts:
                    self._save_and_show("知识库无相关联系人推荐，可尝试 /ask 更具体的问题。")
            else:
                self._save_and_show(result.get("message", "未找到相关知识。"))
                contacts = _normalize_contacts(result.get("suggested_contacts", []))
                if contacts:
                    self._save_and_show("基于知识图谱的推荐联系人:")
                    self._show_contacts_inline(contacts)
                else:
                    # Chain LLM call to suggest contacts
                    self._save_and_show("正在分析谁可能了解此信息...")
                    team = db.get_users()

                    def on_suggest_done(llm_result):
                        self.chat_view.hide_thinking()
                        self._save_and_show(llm_result.get("suggestion", ""))
                        llm_contacts = _normalize_contacts(llm_result.get("suggested_contacts", []))
                        if llm_contacts:
                            self._save_and_show("基于角色分析的推荐联系人（仅供参考）:")
                            self._show_contacts_inline(llm_contacts)
                        else:
                            self._save_and_show("未找到相关联系人。")
                        self.input_bar.enable()
                        self.input_bar.focus()

                    def on_suggest_error(exc):
                        self.chat_view.hide_thinking()
                        self._save_and_show(f"[ERROR] {exc}")
                        self.input_bar.enable()
                        self.input_bar.focus()

                    run_in_thread(
                        llm.suggest_contacts_for_missing_knowledge,
                        args=(question, uname, team),
                        on_done=on_suggest_done, on_error=on_suggest_error, root=self.root,
                    )
                    return  # Don't re-enable input bar yet — wait for LLM chain

            self.input_bar.enable()
            self.input_bar.focus()

        def on_error(exc):
            self.chat_view.hide_thinking()
            self._save_and_show(f"[ERROR] {exc}")
            self.input_bar.enable()
            self.input_bar.focus()

        run_in_thread(
            rag.answer_question, args=(question, uname),
            on_done=on_done, on_error=on_error, root=self.root,
        )

    def _show_contacts_inline(self, contacts):
        """Render contact recommendations as clickable chat bubbles, persisted to DB."""
        if not contacts:
            return
        import json as _json
        for c in contacts:
            db.add_conversation_message(
                self.current_conv_id, self.current_user[0],
                f"[CONTACT] {_json.dumps(c, ensure_ascii=False)}"
            )
            self.chat_view.add_contact_bubble(c, on_click=self._on_contact_clicked)

    def _on_contact_clicked(self, contact):
        """Navigate to private chat with the clicked contact."""
        name = contact.get("name", "")
        recipient = db.get_user_by_name(name)
        if not recipient:
            self._save_and_show(f"用户 '{name}' 不存在。")
            return

        uid = self.current_user[0]
        cid = db.get_or_create_private_chat(uid, recipient[0])
        self.current_conv_id = cid
        self.chat_type = "private"
        self.recipient = recipient
        # Keep sim_mode from parent conversation so clicking a contact
        # from simulator group chat opens a simulator private chat
        if self.sim_mode:
            self._sim_conv_ids.add(cid)
        self._load_current_conversation()
        self.conv_panel.refresh(self.current_user[0])

    def _cmd_send(self, content):
        import router
        from .worker import run_in_thread
        uname = self.current_user[1]

        self.chat_view.show_thinking("路由分析")
        self.input_bar.disable()

        def on_done(result):
            self.chat_view.hide_thinking()
            self.input_bar.enable()
            self.input_bar.focus()

            if "error" in result:
                self._save_and_show(f"[ERROR] {result['error']}")
                return

            routes = result.get("routes", [])
            if not routes:
                self._save_and_show("No recipients identified. Message stored only.")
                return

            lines = [f"Intent: {result['intent']}", f"Routes ({len(routes)}):"]
            for r in routes:
                lines.append(f"  → {r['recipient']}: {r['summary'][:80]}")

            preview = "\n".join(lines)
            self._save_and_show(f"[SEND] 路由预览:\n{preview}")

            if messagebox.askyesno("确认发送", f"{preview}\n\n确认发送?"):
                route_ids = [r["route_id"] for r in routes]
                count = router.confirm_routes(uname, route_ids)
                self._save_and_show(f"[OK] {count} routes confirmed and sent.")

                # Also deliver each route to the recipient's private chat
                sender_user = db.get_user_by_name(uname)
                if sender_user:
                    for r in routes:
                        recipient = db.get_user_by_name(r["recipient"])
                        if recipient:
                            pvt_id = db.get_or_create_private_chat(sender_user[0], recipient[0])
                            db.add_conversation_message(
                                pvt_id, sender_user[0],
                                f"[来自 {uname} 的路由消息] {r['summary']}"
                            )
            else:
                self._save_and_show("[!] Discarded.")

        def on_error(exc):
            self.chat_view.hide_thinking()
            self._save_and_show(f"[ERROR] {exc}")
            self.input_bar.enable()
            self.input_bar.focus()

        run_in_thread(
            router.route_message, args=(uname, content),
            on_done=on_done, on_error=on_error, root=self.root,
        )

    def _cmd_commit(self, content):
        import rag_engine as rag
        from .worker import run_in_thread
        uname = self.current_user[1]

        def on_done(result):
            if "error" in result:
                self._save_and_show(f"[ERROR] {result['error']}")
            else:
                self._save_and_show(f"[OK] Knowledge committed (ID: {result['knowledge_id']})")

        def on_error(exc):
            self._save_and_show(f"[ERROR] {exc}")

        run_in_thread(
            rag.store_knowledge, args=(content, uname),
            on_done=on_done, on_error=on_error, root=self.root,
        )

    def _cmd_rag_mode(self, args):
        current = db.get_project_config("rag_mode", "vector")
        if not args:
            graph_stats = ""
            if current == "graph":
                try:
                    ec = db.get_entity_count()
                    rc = db.get_relation_count()
                    cc = db.get_community_count()
                    graph_stats = f" | 实体:{ec} 关系边:{rc} 社区:{cc}"
                except Exception:
                    pass
            self._save_and_show(f"当前 RAG 模式: {current}{graph_stats}")
            self._save_and_show("用法: /rag_mode vector | /rag_mode graph")
            return

        mode = args.strip().lower()
        if mode not in ("vector", "graph"):
            self._save_and_show(f"无效模式 '{mode}'。可选: vector | graph")
            return

        db.set_project_config("rag_mode", mode)
        self._save_and_show(f"[OK] RAG 模式已切换为: {mode}")

    def _cmd_graph(self):
        try:
            ec = db.get_entity_count()
            rc = db.get_relation_count()
            cc = db.get_community_count()
        except Exception:
            self._save_and_show("Graph data not available (database schema may need migration).")
            return

        self._save_and_show(f"知识图谱状态: 实体 {ec} | 关系边 {rc} | 社区 {cc}")

        if cc > 0:
            communities = db.get_all_communities()
            for comm in communities[:5]:
                cid, label, entities_json, summary, contributors_json = comm
                self._save_and_show(f"  [{label}] {summary or ''}")
                import json
                try:
                    contribs = json.loads(contributors_json) if contributors_json else []
                    names = ", ".join(c["name"] for c in contribs[:3])
                    if names:
                        self._save_and_show(f"    核心贡献者: {names}")
                except Exception:
                    pass

    def _cmd_build_graph(self):
        from .worker import run_in_thread

        self.chat_view.show_thinking("构建知识图谱")
        self.input_bar.disable()
        self._save_and_show("正在从现有知识库构建知识图谱...")

        def on_done(indexed):
            self.chat_view.hide_thinking()
            self._save_and_show(f"[OK] 实体索引完成 ({indexed} 条知识已处理)")

            # Build communities (may take time, show thinking again)
            self.chat_view.show_thinking("社区检测")
            self._save_and_show("正在进行社区检测与摘要...")

            def on_communities_done(comm_count):
                self.chat_view.hide_thinking()
                ec = db.get_entity_count()
                rc = db.get_relation_count()
                self._save_and_show(f"[OK] 图谱构建完成: 实体 {ec} | 关系边 {rc} | 社区 {comm_count}")
                self.input_bar.enable()
                self.input_bar.focus()

            def on_communities_error(exc):
                self.chat_view.hide_thinking()
                self._save_and_show(f"[ERROR] 社区检测失败: {exc}")
                self.input_bar.enable()
                self.input_bar.focus()

            import graph_rag
            run_in_thread(
                graph_rag.build_expertise_communities,
                on_done=on_communities_done,
                on_error=on_communities_error, root=self.root,
            )

        def on_error(exc):
            self.chat_view.hide_thinking()
            self._save_and_show(f"[ERROR] 图谱构建失败: {exc}")
            self.input_bar.enable()
            self.input_bar.focus()

        import graph_rag
        run_in_thread(
            graph_rag.build_full_graph,
            on_done=on_done, on_error=on_error, root=self.root,
        )

    def _cmd_inbox(self):
        user = db.get_user_by_name(self.current_user[1])
        if not user:
            return
        pending = db.get_pending_routes(user[0])
        if not pending:
            self._save_and_show("Inbox is empty.")
            return
        self._save_and_show(f"Inbox ({len(pending)} pending):")
        for r in pending:
            route_id, msg_id, summary, status, created_at, original, sender = r
            self._save_and_show(
                f"  #{route_id} | From: {sender} | {created_at[:19]}\n  {summary[:120]}"
            )

    def _cmd_kb(self):
        entries = db.get_all_knowledge(20)
        if not entries:
            self._save_and_show("Knowledge base is empty.")
            return
        self._save_and_show(f"Knowledge base ({len(entries)} entries):")
        for e in entries:
            kid, content, stype, created, submitter = e
            self._save_and_show(
                f"  [#{kid}] [{stype}] by {submitter} | {created[:19]}\n  {content[:140]}"
            )

    def _cmd_users(self):
        users = db.get_users()
        self._save_and_show(f"Project members ({len(users)}):")
        for u in users:
            admin = " [管理员]" if db.is_admin(u[0]) else ""
            self._save_and_show(f"  [{u[0]}] {u[1]} ({u[2]}){admin}")

    def _cmd_help(self):
        self._save_and_show(
            "可用命令:\n"
            "  /send <消息>    经LLM路由发送消息给项目成员\n"
            "  /ask <问题>     RAG查询知识库\n"
            "  /commit <内容>   提交知识到知识库\n"
            "  /sync           同步当前对话至知识库\n"
            "  /rag_mode [mode] 查看/切换RAG模式 (vector|graph)\n"
            "  /graph          查看知识图谱状态\n"
            "  /build_graph    从现有知识库构建图索引+社区检测\n"
            "  /inbox          查看待处理消息\n"
            "  /kb             查看知识库条目\n"
            "  /users          查看项目成员\n"
            "  /history        刷新聊天历史\n"
            "  /help           显示此帮助\n"
            "  /exit           返回主菜单"
        )


# ── Helpers ──

def _normalize_contacts(contacts):
    """Normalize contacts list: dicts or strings → list of dicts with evidence support."""
    result = []
    for c in contacts:
        if isinstance(c, dict):
            result.append({
                "name": c.get("name", ""),
                "reason": c.get("reason", ""),
                "evidence": c.get("evidence", ""),
                "role": c.get("role", ""),
            })
        elif isinstance(c, str):
            result.append({"name": c, "reason": "", "evidence": "", "role": ""})
    return result


def _pick_recipient_dialog(app):
    """Show a Toplevel dialog to pick a recipient. Returns user tuple or None."""
    users = [u for u in db.get_users() if u[0] != app.current_user[0]]
    if not users:
        messagebox.showinfo("提示", "没有其他用户可私聊。")
        return None

    dlg = tk.Toplevel(app.root)
    dlg.title("选择私聊对象")
    dlg.geometry("300x300")
    dlg.resizable(False, False)
    dlg.transient(app.root)
    dlg.grab_set()

    tk.Label(
        dlg, text="选择聊天对象", font=("Microsoft YaHei", 11, "bold"), pady=10,
    ).pack()

    lb = tk.Listbox(
        dlg, font=("Microsoft YaHei", 11), relief="flat",
        selectbackground="#D0E4F7", activestyle="none",
    )
    lb.pack(fill="both", expand=True, padx=20, pady=(0, 12))
    for u in users:
        lb.insert("end", f"  {u[1]}  —  {u[2]}")

    result = [None]

    def on_ok():
        sel = lb.curselection()
        if sel:
            result[0] = users[sel[0]]
        dlg.destroy()

    def on_cancel():
        dlg.destroy()

    btn_frame = tk.Frame(dlg)
    btn_frame.pack(pady=(0, 16))
    tk.Button(
        btn_frame, text="确定", command=on_ok,
        font=("Microsoft YaHei", 10), relief="flat",
        bg="#4A90D9", fg="white", activebackground="#357ABD",
        padx=20, pady=4, cursor="hand2",
    ).pack(side="left", padx=6)
    tk.Button(
        btn_frame, text="取消", command=on_cancel,
        font=("Microsoft YaHei", 10), relief="flat",
        bg="#E0E0E0", fg="#555", activebackground="#D0D0D0",
        padx=20, pady=4, cursor="hand2",
    ).pack(side="left", padx=6)

    lb.bind("<Double-Button-1>", lambda e: on_ok())
    dlg.protocol("WM_DELETE_WINDOW", on_cancel)
    dlg.wait_window()
    return result[0]
