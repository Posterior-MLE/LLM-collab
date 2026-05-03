import { setScreen, setSimMode } from "../main";
import { state, setMode, notify } from "../state";
import { escapeHtml } from "./ProjectSelect";
import { getOrCreateGroup, getOrCreatePrivate, getOrCreateLLM, simSetWorkspace } from "../api";
import { showRecipientDialog } from "../components/RecipientDialog";
import type { ChatMode, User } from "../types";

export function renderModeSelect(): HTMLElement {
  const el = document.createElement("div");
  el.className = "screen-center";

  const user = state.user!;
  const modes: { label: string; mode: ChatMode; desc: string; icon: string }[] = [
    { label: "群聊", mode: "group", desc: "项目全员自动参与，消息所有人可见", icon: "◆" },
    { label: "私聊", mode: "private", desc: "一对一私密对话", icon: "◇" },
    { label: "LLM 助手", mode: "llm", desc: "与项目专属 AI 对话", icon: "○" },
  ];

  el.innerHTML = `
    <div class="screen-card fade-in">
      <p class="subtitle" style="margin-bottom:0;">${escapeHtml(user.name)} (${escapeHtml(user.role)})</p>
      <h1 style="margin-top:0;">选择交流模式</h1>
      <div class="mode-list" id="mode-list"></div>
      <label class="checkbox-row">
        <input type="checkbox" id="sim-checkbox" />
        模拟器模式 (LLM 扮演其他成员)
      </label>
      <button class="btn-back" id="btn-back">← 返回身份选择</button>
    </div>
  `;

  const listContainer = el.querySelector("#mode-list")!;
  const simCheckbox = el.querySelector("#sim-checkbox") as HTMLInputElement;

  modes.forEach((m) => {
    const btn = document.createElement("button");
    btn.className = "btn";
    btn.innerHTML = `<span style="color:var(--teal-dim);margin-right:8px;">${m.icon}</span>${m.label}<span class="mode-desc">${m.desc}</span>`;
    btn.addEventListener("click", () => onEnterMode(m.mode));
    listContainer.appendChild(btn);
  });

  async function onEnterMode(mode: ChatMode) {
    setMode(mode);
    const sim = simCheckbox.checked;
    setSimMode(sim);

    const project = state.project!.name;
    const uid = state.user!.id;

    try {
      if (mode === "group") {
        const { conversation_id } = await getOrCreateGroup(project);
        enterChat(conversation_id, "group", null);
      } else if (mode === "private") {
        const recipient = await showRecipientDialog(uid);
        if (recipient) {
          const { conversation_id } = await getOrCreatePrivate(uid, recipient.id, project);
          enterChat(conversation_id, "private", recipient);
        }
      } else if (mode === "llm") {
        const { conversation_id } = await getOrCreateLLM(uid, project);
        enterChat(conversation_id, "llm", null);
      }
    } catch (e) {
      alert("进入模式失败: " + String(e));
    }
  }

  function enterChat(convId: number, chatType: string, recipient: User | null) {
    state.currentConvId = convId;
    state.chatType = chatType;
    state.recipient = recipient;
    if (state.simMode) {
      state.simConvIds.add(convId);
      // Set workspace for agent executor
      simSetWorkspace(`projects/${state.project!.name}`, state.project!.name).catch(() => {});
    }
    setScreen("chat");
    notify();
  }

  el.querySelector("#btn-back")!.addEventListener("click", () => setScreen("user"));
  return el;
}
