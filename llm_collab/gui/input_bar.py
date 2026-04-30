"""Bottom input area: text input + Send button."""

import tkinter as tk


class InputBar(tk.Frame):
    def __init__(self, parent, on_send=None, on_input=None):
        super().__init__(parent, bg="#F0F0F0")
        self.on_send = on_send
        self.on_input = on_input
        self._build()

    def _build(self):
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

        self.text = tk.Text(
            self, height=3, font=("Microsoft YaHei", 10),
            wrap="word", relief="flat", borderwidth=1,
            highlightthickness=1, highlightbackground="#D0D0D0",
            padx=8, pady=6,
        )
        self.text.grid(row=0, column=0, sticky="ew", padx=(10, 4), pady=8)
        self.text.bind("<Return>", self._on_enter)
        self.text.bind("<Shift-Return>", self._on_shift_enter)

        self.send_btn = tk.Button(
            self, text="发送", command=self._do_send,
            font=("Microsoft YaHei", 10), relief="flat",
            bg="#4A90D9", fg="white", activebackground="#357ABD",
            activeforeground="white", padx=16, pady=4,
            cursor="hand2",
        )
        self.send_btn.grid(row=0, column=1, sticky="ns", padx=(4, 10), pady=8)

    def _on_enter(self, event):
        if not event.state & 0x1:  # Shift not held
            self._do_send()
            return "break"
        return None

    def _on_shift_enter(self, event):
        self.text.insert("insert", "\n")
        return "break"

    def _do_send(self):
        content = self.text.get("1.0", "end-1c").strip()
        if not content:
            return
        self.text.delete("1.0", "end")

        if content.startswith("/") and self.on_input:
            self.on_input(content)
        elif self.on_send:
            self.on_send(content)

    def disable(self):
        self.text.configure(state="disabled")
        self.send_btn.configure(state="disabled")

    def enable(self):
        self.text.configure(state="normal")
        self.send_btn.configure(state="normal")

    def focus(self):
        self.text.focus_set()
