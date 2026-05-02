"""Scrollable chat bubble display (Canvas + embedded Frames)."""

import tkinter as tk
from datetime import datetime


class ChatView(tk.Frame):
    def __init__(self, parent):
        super().__init__(parent, bg="#F5F5F5")
        self._pending_scroll = None  # debounce id
        self.on_contact_click = None  # callback(contact_dict) set by App
        self._build()

    def _build(self):
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=0)  # header
        self.rowconfigure(2, weight=1)  # canvas

        # Header
        self.header = tk.Label(
            self, text="", font=("Microsoft YaHei", 9),
            bg="#EDEDED", fg="#555555", anchor="w", padx=10, pady=4,
        )
        self.header.grid(row=0, column=0, sticky="ew")

        # Canvas + scrollable frame
        self.canvas = tk.Canvas(self, bg="#F5F5F5", highlightthickness=0)
        self.scrollbar = tk.Scrollbar(
            self, orient="vertical", command=self.canvas.yview
        )
        self.scroll_frame = tk.Frame(self.canvas, bg="#F5F5F5")

        self.scroll_frame.bind(
            "<Configure>",
            lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")),
        )
        self._canvas_window = self.canvas.create_window(
            (0, 0), window=self.scroll_frame, anchor="nw"
        )

        self.canvas.bind("<Configure>", self._on_canvas_configure)
        self.canvas.configure(yscrollcommand=self.scrollbar.set)

        self.canvas.grid(row=2, column=0, sticky="nsew")
        self.scrollbar.grid(row=2, column=1, sticky="ns")

        # Mousewheel — Windows doesn't bubble MouseWheel, so use Enter/Leave
        # to toggle a global bind when the mouse is over the chat area
        self.bind("<Enter>", self._on_chat_enter)
        self.bind("<Leave>", self._on_chat_leave)
        self._mousewheel_bound = False

        # Thinking indicator
        self.thinking_label = tk.Label(
            self.scroll_frame, text="", font=("Microsoft YaHei", 9, "italic"),
            fg="#999999", bg="#F5F5F5",
        )
        self._thinking_job = None
        self._thinking_dots = 0

    def _on_canvas_configure(self, event):
        self.canvas.itemconfig(self._canvas_window, width=event.width)

    def _on_chat_enter(self, event):
        if not self._mousewheel_bound:
            self.bind_all("<MouseWheel>", self._on_mousewheel)
            self._mousewheel_bound = True

    def _on_chat_leave(self, event):
        # Only unbind if mouse actually left the ChatView (not just moved to a child)
        x, y = self.winfo_pointerxy()
        wx = self.winfo_rootx()
        wy = self.winfo_rooty()
        ww = self.winfo_width()
        wh = self.winfo_height()
        if not (wx <= x <= wx + ww and wy <= y <= wy + wh):
            if self._mousewheel_bound:
                self.unbind_all("<MouseWheel>")
                self._mousewheel_bound = False

    def _on_mousewheel(self, event):
        self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    def _scroll_bottom(self):
        # Debounce: schedule a single scroll after idle, not on every add_message call
        if self._pending_scroll:
            self.after_cancel(self._pending_scroll)
        self._pending_scroll = self.after_idle(self._do_scroll_bottom)

    def _do_scroll_bottom(self):
        self._pending_scroll = None
        self.canvas.yview_moveto(1.0)

    # ── Public API ──

    def set_title(self, title, chat_type=""):
        type_labels = {"group": "群聊", "private": "私聊", "llm": "LLM"}
        prefix = type_labels.get(chat_type, "")
        if prefix:
            text = f"  [{prefix}]  {title}"
        else:
            text = title
        if len(text) > 60:
            text = text[:57] + "..."
        self.header.configure(text=text)

    def clear(self):
        if self._pending_scroll:
            self.after_cancel(self._pending_scroll)
            self._pending_scroll = None
        for w in self.scroll_frame.winfo_children():
            if w is not self.thinking_label:
                w.destroy()

    def load_conversation(self, conv_id, current_user_id):
        """Fetch all messages from DB and render."""
        self.clear()
        self.canvas.yview_moveto(0.0)
        import database as db
        import json as _json
        msgs = db.get_conversation_messages(conv_id)
        if msgs:
            for m in msgs:
                msg_id, content, created_at, sender_name = m
                is_self = False
                sender = db.get_user_by_name(sender_name)
                if sender and sender[0] == current_user_id:
                    is_self = True

                if content.startswith("[SYS] "):
                    self.add_system_message(content[6:])
                elif content.startswith("[LLM] "):
                    reply = content[6:]
                    self.add_message("LLM", reply, created_at, is_self=False)
                elif content.startswith("[KB] "):
                    answer = content[5:]
                    self.add_message("知识库", answer, created_at, is_self=False)
                elif content.startswith("[CONTACT] "):
                    try:
                        contact = _json.loads(content[10:])
                        self.add_contact_bubble(contact, on_click=self.on_contact_click)
                    except Exception:
                        # Fallback: show as system message
                        self.add_system_message(content)
                else:
                    self.add_message(sender_name, content, created_at, is_self=is_self)
        self.after_idle(self._do_scroll_bottom)

    def add_message(self, sender_name, content, timestamp=None, is_self=False):
        """Append a single chat bubble."""
        if timestamp is None:
            timestamp = datetime.now().strftime("%H:%M")
        elif len(timestamp) > 10:
            try:
                dt = datetime.strptime(timestamp[:19], "%Y-%m-%d %H:%M:%S")
                timestamp = dt.strftime("%H:%M")
            except ValueError:
                timestamp = timestamp[:16]

        bubble = _BubbleFrame(
            self.scroll_frame,
            sender_name=sender_name,
            content=content,
            timestamp=timestamp,
            is_self=is_self,
        )
        anchor = "e" if is_self else "w"
        bubble.pack(anchor=anchor, padx=12, pady=3, fill="x")
        self._scroll_bottom()

    def add_system_message(self, text):
        label = _SelectableText(
            self.scroll_frame, text=text,
            font=("Microsoft YaHei", 9, "italic"),
            fg="#999999", bg="#F5F5F5",
            width=500,
        )
        label.pack(anchor="center", padx=12, pady=2)
        self._scroll_bottom()

    def add_contact_bubble(self, contact, on_click=None):
        """Add a clickable contact recommendation bubble.
        contact: dict with {name, reason, evidence, role}
        on_click(contact): called when bubble is clicked.
        """
        bubble = _ContactBubble(
            self.scroll_frame,
            contact=contact,
            on_click=lambda c=contact: on_click(c) if on_click else None,
        )
        bubble.pack(anchor="w", padx=12, pady=4, fill="x")
        self._scroll_bottom()

    def show_thinking(self, name="Thinking"):
        self.thinking_label.configure(text=f"  {name}...")
        self.thinking_label.pack(anchor="w", padx=20, pady=4)
        self._animate_thinking(name)

    def hide_thinking(self):
        if self._thinking_job:
            self.after_cancel(self._thinking_job)
            self._thinking_job = None
        self.thinking_label.pack_forget()

    def _animate_thinking(self, name):
        self._thinking_dots = (self._thinking_dots + 1) % 4
        dots = "." * self._thinking_dots + " " * (3 - self._thinking_dots)
        self.thinking_label.configure(text=f"  {name}{dots}")
        self._thinking_job = self.after(400, lambda: self._animate_thinking(name))


# ── Bubble widget ──

SELF_BG = "#95EC69"
OTHER_BG = "#FFFFFF"


class _BubbleFrame(tk.Frame):
    def __init__(self, parent, sender_name, content, timestamp, is_self):
        super().__init__(parent, bg="#F5F5F5")

        max_width = 420

        name_anchor = "e" if is_self else "w"
        name_label = tk.Label(
            self, text=sender_name,
            font=("Microsoft YaHei", 9, "bold"),
            fg="#666666", bg="#F5F5F5",
            anchor=name_anchor,
        )
        name_label.pack(anchor=name_anchor, padx=0)

        bubble_bg = SELF_BG if is_self else OTHER_BG
        hl = 1 if not is_self else 0
        hlbg = "#E0E0E0" if not is_self else bubble_bg
        bubble = tk.Frame(
            self, bg=bubble_bg,
            highlightthickness=hl,
            highlightbackground=hlbg,
            highlightcolor=hlbg,
        )

        msg_label = _SelectableText(
            bubble, text=content,
            font=("Microsoft YaHei", 10),
            bg=bubble_bg, fg="#222222",
            width=max_width,
        )
        msg_label.pack()

        side = "e" if is_self else "w"
        bubble.pack(anchor=side, pady=0)

        ts_label = tk.Label(
            self, text=timestamp,
            font=("Microsoft YaHei", 7),
            fg="#AAAAAA", bg="#F5F5F5",
            anchor=name_anchor,
        )
        ts_label.pack(anchor=name_anchor)


# ── Contact recommendation bubble (clickable) ──

CONTACT_BG = "#E8F4FD"
CONTACT_BORDER = "#B0D4F0"
CONTACT_ACCENT = "#2B7BD6"


class _ContactBubble(tk.Frame):
    """A clickable bubble showing a recommended contact with evidence.
    Clicking navigates to private chat with that person.
    """

    def __init__(self, parent, contact, on_click=None):
        super().__init__(parent, bg="#F5F5F5")

        name = contact.get("name", "")
        reason = contact.get("reason", "")
        evidence = contact.get("evidence", "")
        role = contact.get("role", "")

        # Outer card (only the card + children are clickable)
        card = tk.Frame(
            self, bg=CONTACT_BG, cursor="hand2",
            highlightthickness=1,
            highlightbackground=CONTACT_BORDER,
        )

        # Header: contact name + role
        header_text = f"联系人: {name}"
        if role:
            header_text += f" ({role})"
        header = tk.Label(
            card, text=header_text,
            font=("Microsoft YaHei", 10, "bold"),
            bg=CONTACT_BG, fg="#1A3A5C",
            anchor="w", padx=12, pady=4,
        )
        header.pack(anchor="w")

        # Reason
        if reason:
            reason_label = tk.Label(
                card, text=reason,
                font=("Microsoft YaHei", 9),
                bg=CONTACT_BG, fg="#445566",
                wraplength=400, justify="left",
                anchor="w", padx=12, pady=1,
            )
            reason_label.pack(anchor="w")

        # Evidence
        if evidence:
            ev_text = evidence[:200]
            if len(evidence) > 200:
                ev_text += "..."
            ev_label = tk.Label(
                card, text=f"证据: {ev_text}",
                font=("Microsoft YaHei", 8, "italic"),
                bg=CONTACT_BG, fg="#8899AA",
                wraplength=400, justify="left",
                anchor="w", padx=12, pady=1,
            )
            ev_label.pack(anchor="w")

        # Click hint
        hint = tk.Label(
            card, text="点击发起私聊 →",
            font=("Microsoft YaHei", 9),
            bg=CONTACT_BG, fg=CONTACT_ACCENT,
            anchor="w", padx=12, pady=4,
        )
        hint.pack(anchor="w")

        card.pack(anchor="w")

        # Bind click only to the card and its children (not the outer fill frame)
        for widget in [card, header, hint] + ([reason_label] if reason else []) + ([ev_label] if evidence else []):
            widget.bind("<Button-1>", lambda e, cb=on_click: cb() if cb else None)
            widget.bind("<Enter>", lambda e, c=card: self._on_enter(c))
            widget.bind("<Leave>", lambda e, c=card: self._on_leave(c))

    def _on_enter(self, card):
        card.configure(highlightbackground="#5A9ED4", highlightthickness=2)

    def _on_leave(self, card):
        card.configure(highlightbackground=CONTACT_BORDER, highlightthickness=1)


# ── Selectable text (read-only Text styled as Label) ──

class _SelectableText(tk.Text):
    """A read-only Text widget that looks like a Label but allows text selection."""

    def __init__(self, parent, text="", font=None, fg="#222222", bg="#FFFFFF", width=420):
        char_width = max(width // 7, 20)
        super().__init__(
            parent,
            font=font,
            fg=fg, bg=bg,
            wrap="word",
            width=char_width,
            borderwidth=0,
            highlightthickness=0,
            relief="flat",
            padx=12, pady=8,
            cursor="xterm",
            height=1,
            selectbackground="#B0D4F0",
            selectforeground="#222222",
        )
        self.bind("<Button-1>", lambda e: self.focus_set())
        self.insert("1.0", text)
        self.configure(state="disabled")
        self._auto_height()

    def _auto_height(self):
        text = self.get("1.0", "end-1c")
        char_width = max(int(self.cget("width")), 1)
        lines = 0
        for line in text.split("\n"):
            # CJK chars ~2x width of ASCII; average ~1.5
            visual_len = sum(2 if ord(c) > 0x2000 else 1 for c in line)
            lines += max(1, -(-visual_len // char_width))  # ceil division
        self.configure(height=max(lines, 1))
