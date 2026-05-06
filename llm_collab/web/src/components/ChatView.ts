import type { Message, Contact, AgentMessage } from "../types";
import { escapeHtml } from "../screens/ProjectSelect";
import { renderMarkdown } from "../markdown";

export class AgentLogHandle {
  private el: HTMLElement;
  private logBody: HTMLElement;
  private statusEl: HTMLElement;
  private badgeEl: HTMLElement;
  private expanded = false;
  private _terminal = false;

  get isActive(): boolean { return !this._terminal; }

  constructor(characterName: string, task: string) {
    this.el = document.createElement("div");
    this.el.className = "agent-log-entry";

    const header = document.createElement("div");
    header.className = "agent-log-header";

    this.badgeEl = document.createElement("span");
    this.badgeEl.className = "agent-log-badge";
    this.badgeEl.textContent = "⏳ 执行中";

    const nameEl = document.createElement("span");
    nameEl.className = "agent-log-name";
    nameEl.textContent = characterName;

    this.statusEl = document.createElement("span");
    this.statusEl.className = "agent-log-task";
    this.statusEl.textContent = task.length > 60 ? task.slice(0, 60) + "…" : task;

    const toggleBtn = document.createElement("button");
    toggleBtn.className = "agent-log-toggle";
    toggleBtn.textContent = "展开 ▼";

    header.appendChild(this.badgeEl);
    header.appendChild(nameEl);
    header.appendChild(this.statusEl);
    header.appendChild(toggleBtn);

    this.logBody = document.createElement("div");
    this.logBody.className = "agent-log-body";
    this.logBody.style.display = "none";

    header.addEventListener("click", () => {
      this.expanded = !this.expanded;
      if (this.expanded) {
        const px = Math.max(250, Math.floor(window.innerHeight * 0.55));
        this.logBody.style.height = px + "px";
        this.logBody.style.display = "block";
        toggleBtn.textContent = "收起 ▲";
        requestAnimationFrame(() => {
          requestAnimationFrame(() => {
            this.el.scrollIntoView({ behavior: "smooth", block: "start" });
          });
        });
      } else {
        this.logBody.style.display = "none";
        this.logBody.style.height = "";
        toggleBtn.textContent = "展开 ▼";
      }
    });

    this.el.appendChild(header);
    this.el.appendChild(this.logBody);
  }

  updateMessages(messages: AgentMessage[]): void {
    // Auto-expand on first meaningful data so the user sees the live chain
    if (!this.expanded && messages.length > 0) {
      this.expanded = true;
      const px = Math.max(250, Math.floor(window.innerHeight * 0.55));
      this.logBody.style.height = px + "px";
      this.logBody.style.display = "block";
      const toggleBtn = this.el.querySelector(".agent-log-toggle") as HTMLElement;
      if (toggleBtn) toggleBtn.textContent = "收起 ▲";
      requestAnimationFrame(() => {
        requestAnimationFrame(() => {
          this.el.scrollIntoView({ behavior: "smooth", block: "start" });
        });
      });
    }
    if (messages.length === 0) {
      this.logBody.innerHTML = "<div class='agent-log-empty'>等待 Agent 响应…</div>";
      return;
    }
    let html = "";
    for (const m of messages) {
      if (m.type === "text") {
        const label = m.role === "user" ? "📤 任务" : "🤖 回复";
        html += `<div class="agent-log-msg agent-log-msg--${m.role}">
          <span class="agent-log-label">${label}</span>
          <pre>${escapeHtml((m.content || "").slice(0, 2000))}</pre>
        </div>`;
      } else if (m.type === "reasoning") {
        html += `<div class="agent-log-msg agent-log-msg--reasoning">
          <span class="agent-log-label">🧠 思考</span>
          <pre>${escapeHtml((m.content || "").slice(0, 2000))}</pre>
        </div>`;
      } else if (m.type === "tool") {
        const statusIcon: Record<string, string> = { pending: "⏳", running: "⚡", completed: "✅", error: "❌" };
        const icon = statusIcon[m.tool_status || ""] || "🔧";
        let detail = "";
        if (m.tool_input) {
          detail += `<div class="agent-log-detail"><span class="agent-log-detail-label">输入:</span><pre>${escapeHtml(m.tool_input.slice(0, 1000))}</pre></div>`;
        }
        if (m.tool_output) {
          detail += `<div class="agent-log-detail"><span class="agent-log-detail-label">输出:</span><pre>${escapeHtml(m.tool_output.slice(0, 2000))}</pre></div>`;
        }
        if (m.tool_error) {
          detail += `<div class="agent-log-detail"><span class="agent-log-detail-label">错误:</span><pre class="agent-log-err">${escapeHtml(m.tool_error)}</pre></div>`;
        }
        const title = m.tool_title ? ` — ${escapeHtml(m.tool_title)}` : "";
        html += `<div class="agent-log-msg agent-log-msg--tool">
          <span class="agent-log-label">${icon} ${escapeHtml(m.tool || "?")} [${m.tool_status || "?"}]${title}</span>
          ${detail}
        </div>`;
      } else if (m.type === "step") {
        html += `<div class="agent-log-msg agent-log-msg--step">
          <span class="agent-log-label">${escapeHtml(m.content || "")}</span>
        </div>`;
      } else if (m.type === "agent") {
        html += `<div class="agent-log-msg agent-log-msg--agent">
          <span class="agent-log-label">🤖 ${escapeHtml(m.content || "")}</span>
        </div>`;
      } else if (m.type === "subtask") {
        html += `<div class="agent-log-msg agent-log-msg--subtask">
          <span class="agent-log-label">📋 子任务</span>
          <pre>${escapeHtml((m.content || "").slice(0, 1000))}</pre>
        </div>`;
      } else if (m.type === "retry") {
        html += `<div class="agent-log-msg agent-log-msg--retry">
          <span class="agent-log-label">🔄 ${escapeHtml(m.content || "")}</span>
        </div>`;
      } else if (m.type === "snapshot") {
        html += `<div class="agent-log-msg agent-log-msg--snapshot">
          <span class="agent-log-label">📸 快照</span>
          <pre>${escapeHtml((m.content || "").slice(0, 2000))}</pre>
        </div>`;
      } else if (m.type === "patch") {
        html += `<div class="agent-log-msg agent-log-msg--patch">
          <span class="agent-log-label">📝 ${escapeHtml(m.content || "")}</span>
        </div>`;
      }
    }
    // Only auto-scroll if user is already near the bottom (within 60px).
    // If user has scrolled up to read earlier content, don't yank them down.
    const atBottom = this.logBody.scrollHeight - this.logBody.scrollTop - this.logBody.clientHeight < 60;
    this.logBody.innerHTML = html;
    if (atBottom) {
      this.logBody.scrollTop = this.logBody.scrollHeight;
    }
  }

  setStatus(status: string, error?: string | null): void {
    switch (status) {
      case "starting":
        this.badgeEl.textContent = "⏳ 启动中";
        this.badgeEl.className = "agent-log-badge agent-log-badge--running";
        break;
      case "running":
        this.badgeEl.textContent = "⏳ 执行中";
        this.badgeEl.className = "agent-log-badge agent-log-badge--running";
        break;
      case "done":
        this.badgeEl.textContent = "✅ 完成";
        this.badgeEl.className = "agent-log-badge agent-log-badge--done";
        this._terminal = true;
        break;
      case "error":
        this.badgeEl.textContent = "❌ 失败";
        this.badgeEl.className = "agent-log-badge agent-log-badge--error";
        this._terminal = true;
        if (error) {
          this.statusEl.textContent = error.slice(0, 80);
        }
        break;
      case "timeout":
        this.badgeEl.textContent = "⏰ 超时";
        this.badgeEl.className = "agent-log-badge agent-log-badge--error";
        this._terminal = true;
        break;
    }
  }

  getElement(): HTMLElement {
    return this.el;
  }
}

export class ChatView {
  private el: HTMLElement;
  private scrollEl: HTMLElement;
  private onContactClick: ((contact: Contact) => void) | null;
  private _agentLogs: Map<string, AgentLogHandle> = new Map();

  constructor(onContactClick?: (contact: Contact) => void) {
    this.onContactClick = onContactClick || null;
    this.el = document.createElement("div");
    this.el.className = "chat-view";

    this.scrollEl = this.el;
  }

  getElement(): HTMLElement {
    return this.el;
  }

  clear(): void {
    this.el.innerHTML = "";
  }

  loadMessages(
    messages: Message[],
    currentUserId: number,
    onContactClick?: (contact: Contact) => void,
    isContactVisited?: (name: string) => boolean,
  ): void {
    // Preserve active agent log handles across clear
    const activeLogs = [...this._agentLogs.values()].filter(h => h.isActive);
    this.clear();
    for (const m of messages) {
      const content = m.content;
      if (content.startsWith("[SYS] ")) {
        this.addSystemMessage(content.slice(6));
      } else if (content.startsWith("[LLM] ")) {
        this.addMessage("LLM", content.slice(6), false);
      } else if (content.startsWith("[KB] ")) {
        this.addMessage("知识库", content.slice(5), false, "kb");
      } else if (content.startsWith("[CONTACT] ")) {
        try {
          const contact = JSON.parse(content.slice(10));
          const visited = isContactVisited ? isContactVisited(contact.name) : false;
          this.addContactBubble(contact, onContactClick || this.onContactClick || undefined, visited);
        } catch (e) {
          this.addSystemMessage(content);
        }
      } else {
        const isSelf = m.sender_id === currentUserId;
        this.addMessage(m.sender_name, content, isSelf);
      }
    }
    // Re-attach active agent log panels that survived the clear
    for (const handle of activeLogs) {
      this.el.appendChild(handle.getElement());
    }
  }

  addMessage(
    senderName: string,
    content: string,
    isSelf: boolean,
    type: "normal" | "kb" = "normal",
  ): void {
    const now = new Date();
    const timestamp = `${String(now.getHours()).padStart(2, "0")}:${String(now.getMinutes()).padStart(2, "0")}`;

    const row = document.createElement("div");
    row.className = "msg-row";
    if (isSelf) {
      row.classList.add("self");
    } else {
      row.classList.add("other");
    }
    if (type === "kb") row.classList.add("kb");

    const senderEl = document.createElement("div");
    senderEl.className = "msg-sender";
    senderEl.textContent = senderName + (type === "kb" ? " (知识库)" : "");

    const bubble = document.createElement("div");
    bubble.className = "msg-bubble";
    bubble.innerHTML = renderMarkdown(content);

    const timeEl = document.createElement("div");
    timeEl.className = "msg-time";
    timeEl.textContent = timestamp;

    row.appendChild(senderEl);
    row.appendChild(bubble);
    row.appendChild(timeEl);

    this.el.appendChild(row);
    this.scrollToBottom();
  }

  addSystemMessage(text: string): void {
    const el = document.createElement("div");
    el.className = "msg-system";
    el.innerHTML = renderMarkdown(text);
    this.el.appendChild(el);
    this.scrollToBottom();
  }

  addContactBubble(
    contact: Contact,
    onClick?: (contact: Contact) => void,
    visited?: boolean,
  ): void {
    const el = document.createElement("div");
    el.className = visited ? "contact-bubble contact-bubble--visited" : "contact-bubble";

    const headerText = contact.role
      ? `联系人: ${contact.name} (${contact.role})`
      : `联系人: ${contact.name}`;

    let html = `<div class="contact-header">${escapeHtml(headerText)}</div>`;
    if (contact.reason) {
      html += `<div class="contact-reason">${escapeHtml(contact.reason)}</div>`;
    }
    if (contact.evidence) {
      const evText = contact.evidence.length > 200
        ? contact.evidence.slice(0, 200) + "..."
        : contact.evidence;
      html += `<div class="contact-evidence">证据: ${escapeHtml(evText)}</div>`;
    }
    html += visited
      ? `<div class="contact-hint">已联系 →</div>`
      : `<div class="contact-hint">点击发起私聊 →</div>`;

    el.innerHTML = html;
    el.addEventListener("click", () => {
      if (onClick) onClick(contact);
    });

    this.el.appendChild(el);
    this.scrollToBottom();
  }

  addAgentLog(characterName: string, task: string): AgentLogHandle {
    // Remove previous terminal log for same character if any
    const prev = this._agentLogs.get(characterName);
    if (prev && !prev.isActive) {
      this._agentLogs.delete(characterName);
    }
    const handle = new AgentLogHandle(characterName, task);
    this._agentLogs.set(characterName, handle);
    this.el.appendChild(handle.getElement());
    this.scrollToBottom();
    return handle;
  }

  scrollToBottom(): void {
    requestAnimationFrame(() => {
      this.scrollEl.scrollTop = this.scrollEl.scrollHeight;
    });
  }
}
