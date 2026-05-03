import { state } from "../state";
import { listConversations, getOrCreateGroup, getOrCreatePrivate, getOrCreateLLM } from "../api";
import { showRecipientDialog } from "./RecipientDialog";
import type { Conversation } from "../types";
import { escapeHtml } from "../screens/ProjectSelect";

export function renderConversationPanel(
  onSelect: (convId: number | null) => void
): HTMLElement {
  const el = document.createElement("div");
  el.className = "conv-panel";

  el.innerHTML = `
    <div class="panel-header">
      <input class="search-input" id="conv-search" placeholder="搜索会话..." />
    </div>
    <div class="btn-row">
      <button class="btn-small" id="btn-group">+群聊</button>
      <button class="btn-small" id="btn-private">+私聊</button>
      <button class="btn-small" id="btn-llm">+LLM</button>
    </div>
    <div class="conv-list" id="conv-list"></div>
    <div class="panel-footer">
      <button class="btn-home" id="btn-home">← 主页</button>
    </div>
  `;

  const searchInput = el.querySelector("#conv-search") as HTMLInputElement;
  const listEl = el.querySelector("#conv-list")!;

  async function loadConversations(filter = ""): Promise<void> {
    if (!state.user) return;
    const project = state.project!.name;
    try {
      const { conversations } = await listConversations(state.user.id, project);
      listEl.innerHTML = "";

      let filtered = conversations;
      if (filter) {
        filtered = conversations.filter(c =>
          c.topic.toLowerCase().includes(filter.toLowerCase())
        );
      }

      if (!filtered.length) {
        listEl.innerHTML = `<p class="empty-state">${filter ? "无匹配会话" : "暂无会话"}</p>`;
        return;
      }

      const typeIcons: Record<string, string> = { group: "[群]", private: "[私]", llm: "[LLM]" };
      for (const c of filtered) {
        const icon = typeIcons[c.chat_type] || "[?]";
        const item = document.createElement("div");
        item.className = "conv-item";
        if (c.id === state.currentConvId) item.classList.add("active");
        item.innerHTML = `<span class="conv-icon">${icon}</span>${escapeHtml(c.topic)}`;
        item.addEventListener("click", () => {
          onSelect(c.id);
        });
        listEl.appendChild(item);
      }
    } catch (e) {
      listEl.innerHTML = `<p class="empty-state">加载失败</p>`;
    }
  }

  searchInput.addEventListener("input", () => {
    loadConversations(searchInput.value.trim());
  });

  // Placeholder behavior
  searchInput.value = "搜索会话...";
  searchInput.style.color = "var(--text-muted)";
  searchInput.addEventListener("focus", () => {
    if (searchInput.value === "搜索会话...") {
      searchInput.value = "";
      searchInput.style.color = "";
    }
  });
  searchInput.addEventListener("blur", () => {
    if (!searchInput.value.trim()) {
      searchInput.value = "搜索会话...";
      searchInput.style.color = "var(--text-muted)";
    }
  });

  async function newGroup() {
    const project = state.project!.name;
    const { conversation_id } = await getOrCreateGroup(project);
    await loadConversations();
    onSelect(conversation_id);
  }

  async function newPrivate() {
    if (!state.user) return;
    const recipient = await showRecipientDialog(state.user.id);
    if (recipient) {
      const project = state.project!.name;
      const { conversation_id } = await getOrCreatePrivate(state.user.id, recipient.id, project);
      await loadConversations();
      onSelect(conversation_id);
    }
  }

  async function newLLM() {
    if (!state.user) return;
    const project = state.project!.name;
    const { conversation_id } = await getOrCreateLLM(state.user.id, project);
    await loadConversations();
    onSelect(conversation_id);
  }

  el.querySelector("#btn-group")!.addEventListener("click", newGroup);
  el.querySelector("#btn-private")!.addEventListener("click", newPrivate);
  el.querySelector("#btn-llm")!.addEventListener("click", newLLM);
  el.querySelector("#btn-home")!.addEventListener("click", () => onSelect(null));

  loadConversations();
  return el;
}
