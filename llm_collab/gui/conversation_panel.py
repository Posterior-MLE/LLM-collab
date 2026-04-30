"""Left sidebar: conversation list with search and new-chat buttons."""

import tkinter as tk
import database as db


class ConversationPanel(tk.Frame):
    def __init__(self, parent, on_select=None, current_user_id=None):
        super().__init__(parent, bg="#F0F0F0", width=240)
        self.on_select = on_select
        self.current_user_id = current_user_id
        self._conv_ids = []  # parallel to listbox items
        self._build()

    def _build(self):
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=0)
        self.rowconfigure(1, weight=0)
        self.rowconfigure(2, weight=1)
        self.rowconfigure(3, weight=0)

        # Search
        self.search_var = tk.StringVar()
        search_entry = tk.Entry(
            self, textvariable=self.search_var,
            font=("Microsoft YaHei", 10), relief="flat",
            highlightthickness=1, highlightbackground="#D0D0D0",
            fg="#333333",
        )
        search_entry.grid(row=0, column=0, sticky="ew", padx=8, pady=(10, 6), ipady=4)
        self._placeholder_active = True
        self._set_placeholder(search_entry)
        search_entry.bind("<FocusIn>", lambda e: self._clear_placeholder(e.widget))
        search_entry.bind("<FocusOut>", lambda e: self._set_placeholder(e.widget))

        # Buttons row
        btn_frame = tk.Frame(self, bg="#F0F0F0")
        btn_frame.grid(row=1, column=0, sticky="ew", padx=8, pady=(0, 8))
        for i in range(3):
            btn_frame.columnconfigure(i, weight=1)

        tk.Button(
            btn_frame, text="+群聊", command=self._on_new_group,
            font=("Microsoft YaHei", 8), relief="flat",
            bg="#E8E8E8", fg="#555", activebackground="#D0D0D0",
            cursor="hand2", padx=6, pady=2,
        ).grid(row=0, column=0, sticky="ew", padx=1)

        tk.Button(
            btn_frame, text="+私聊", command=self._on_new_private,
            font=("Microsoft YaHei", 8), relief="flat",
            bg="#E8E8E8", fg="#555", activebackground="#D0D0D0",
            cursor="hand2", padx=6, pady=2,
        ).grid(row=0, column=1, sticky="ew", padx=1)

        tk.Button(
            btn_frame, text="+LLM", command=self._on_new_llm,
            font=("Microsoft YaHei", 8), relief="flat",
            bg="#E8E8E8", fg="#555", activebackground="#D0D0D0",
            cursor="hand2", padx=6, pady=2,
        ).grid(row=0, column=2, sticky="ew", padx=1)

        # Conversation list
        self.listbox = tk.Listbox(
            self, font=("Microsoft YaHei", 10), relief="flat",
            borderwidth=0, highlightthickness=0,
            bg="#FFFFFF", fg="#333333",
            selectbackground="#D0E4F7", selectforeground="#222222",
            activestyle="none", cursor="hand2",
        )
        self.listbox.grid(row=2, column=0, sticky="nsew", padx=8, pady=(0, 8))
        self.listbox.bind("<<ListboxSelect>>", self._on_listbox_select)

        # Trace on search (after listbox exists)
        self.search_var.trace_add("write", lambda *a: self._on_search())

        # Home button at bottom
        tk.Button(
            self, text="← 主页", command=self._on_home,
            font=("Microsoft YaHei", 9), relief="flat",
            bg="#E8E8E8", fg="#555", activebackground="#D0D0D0",
            cursor="hand2", padx=8, pady=4,
        ).grid(row=3, column=0, sticky="ew", padx=8, pady=(0, 10))

    def _set_placeholder(self, entry):
        if entry.get().strip() == "":
            self._placeholder_active = True
            entry.configure(fg="#AAAAAA")
            entry.delete(0, "end")
            entry.insert(0, "搜索会话...")

    def _clear_placeholder(self, entry):
        if self._placeholder_active:
            self._placeholder_active = False
            entry.delete(0, "end")
            entry.configure(fg="#333333")

    def _on_listbox_select(self, event):
        sel = self.listbox.curselection()
        if sel:
            idx = sel[0]
            if 0 <= idx < len(self._conv_ids):
                cid = self._conv_ids[idx]
                if self.on_select:
                    self.on_select(cid)

    def _on_new_group(self):
        project = db.get_active_project()
        if project and self.current_user_id:
            cid = db.get_or_create_group_chat(project)
            self.refresh(self.current_user_id)
            self._select_conv(cid)

    def _on_new_private(self):
        if not self.current_user_id:
            return
        recipient = _pick_recipient(self, self.current_user_id)
        if recipient:
            cid = db.get_or_create_private_chat(self.current_user_id, recipient[0])
            self.refresh(self.current_user_id)
            self._select_conv(cid)

    def _on_new_llm(self):
        if self.current_user_id:
            cid = db.get_or_create_llm_chat(self.current_user_id)
            self.refresh(self.current_user_id)
            self._select_conv(cid)

    def _on_home(self):
        if self.on_select:
            self.on_select(None)  # Signal to return to startup

    def _select_conv(self, conv_id):
        try:
            idx = self._conv_ids.index(conv_id)
            self.listbox.selection_clear(0, "end")
            self.listbox.selection_set(idx)
            self.listbox.see(idx)
        except ValueError:
            pass
        if self.on_select:
            self.on_select(conv_id)

    def _on_search(self):
        query = self.search_var.get().strip().lower()
        if self._placeholder_active:
            query = ""
        self.refresh(self.current_user_id, filter_text=query)

    # ── Public API ──

    def set_user(self, user_id):
        self.current_user_id = user_id

    def refresh(self, user_id=None, filter_text=""):
        if user_id is not None:
            self.current_user_id = user_id
        if self.current_user_id is None:
            return

        self.listbox.delete(0, "end")
        self._conv_ids.clear()

        convs = db.get_conversations_for_user(self.current_user_id)
        type_icons = {"group": "[群]", "private": "[私]", "llm": "[LLM]"}
        seen_group = False  # only one group chat entry

        for i, c in enumerate(convs):
            cid, topic, created_at = c
            ct = db.get_conversation_chat_type(cid) or "private"

            # Deduplicate: only show the first (canonical) group chat
            if ct == "group":
                if seen_group:
                    continue
                seen_group = True

            icon = type_icons.get(ct, "[?]")
            label = f"{icon} {topic}"

            if filter_text and filter_text not in label.lower():
                continue

            self.listbox.insert("end", label)
            self._conv_ids.append(cid)

    def get_selected_conv_id(self):
        sel = self.listbox.curselection()
        if sel and 0 <= sel[0] < len(self._conv_ids):
            return self._conv_ids[sel[0]]
        return None


def _pick_recipient(parent, current_user_id):
    """Show a Toplevel dialog to pick a recipient for private chat."""
    users = [u for u in db.get_users() if u[0] != current_user_id]
    if not users:
        return None

    dlg = tk.Toplevel(parent)
    dlg.title("选择私聊对象")
    dlg.geometry("280x280")
    dlg.resizable(False, False)
    dlg.transient(parent)
    dlg.grab_set()

    tk.Label(
        dlg, text="选择聊天对象", font=("Microsoft YaHei", 11, "bold"),
        pady=10,
    ).pack()

    lb = tk.Listbox(
        dlg, font=("Microsoft YaHei", 10), relief="flat",
        selectbackground="#D0E4F7",
    )
    lb.pack(fill="both", expand=True, padx=16, pady=(0, 10))

    for u in users:
        lb.insert("end", f"{u[1]} ({u[2]})")

    result = [None]

    def on_ok():
        sel = lb.curselection()
        if sel:
            result[0] = users[sel[0]]
        dlg.destroy()

    def on_cancel():
        dlg.destroy()

    btn_frame = tk.Frame(dlg)
    btn_frame.pack(pady=(0, 12))
    tk.Button(
        btn_frame, text="确定", command=on_ok,
        font=("Microsoft YaHei", 9), relief="flat",
        bg="#4A90D9", fg="white", padx=16, pady=4, cursor="hand2",
    ).pack(side="left", padx=4)
    tk.Button(
        btn_frame, text="取消", command=on_cancel,
        font=("Microsoft YaHei", 9), relief="flat",
        bg="#E0E0E0", fg="#555", padx=16, pady=4, cursor="hand2",
    ).pack(side="left", padx=4)

    lb.bind("<Double-Button-1>", lambda e: on_ok())

    dlg.wait_window()
    return result[0]
