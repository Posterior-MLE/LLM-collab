import { state, notify, setScreen, setSimMode } from "../state";
import { setMode } from "../state";
import { render as rerenderApp } from "../main";
import { renderConversationPanel } from "../components/ConversationPanel";
import { ChatView, AgentLogHandle } from "../components/ChatView";
import { InputBar } from "../components/InputBar";
import { showRecipientDialog } from "../components/RecipientDialog";
import {
  sendMessage, getConversation, getMessages,
  getOrCreatePrivate, getOrCreateGroup, getOrCreateLLM,
  llmChat, llmRoute, confirmRoutes, llmAsk, suggestContacts,
  commitKnowledge, syncConversation, getInbox,
  listKnowledge, getGraphStats, buildGraph, getConfig, setConfig,
  simGroup, simPrivate, simAgentReport, simAgentExecute, simAgentStatus,
  listUsers, getCharacters,
} from "../api";
import type { Contact, SimResponse, AgentReport, AgentStatus } from "../types";
import { escapeHtml } from "./ProjectSelect";

let chatView: ChatView;
let inputBar: InputBar;
let convPanelEl: HTMLElement;
let headerEl: HTMLElement;
let thinkingEl: HTMLElement;
let charactersCache: Record<string, { role: string; persona: string }> | null = null;

async function ensureCharacters(): Promise<Record<string, { role: string; persona: string }>> {
  if (!charactersCache) {
    const result = await getCharacters(state.project!.name);
    charactersCache = result.characters;
  }
  return charactersCache;
}

export function renderChatScreen(): HTMLElement {
  const el = document.createElement("div");
  el.className = "chat-layout fade-in";

  // Left sidebar
  convPanelEl = renderConversationPanel(onConvSelected);

  // Right side
  const chatArea = document.createElement("div");
  chatArea.className = "chat-area";

  headerEl = document.createElement("div");
  headerEl.className = "chat-header";
  headerEl.textContent = "";

  chatView = new ChatView(onContactClick);
  const chatViewEl = chatView.getElement();

  // Thinking indicator
  thinkingEl = document.createElement("div");
  thinkingEl.className = "thinking";
  thinkingEl.style.display = "none";
  thinkingEl.innerHTML = '<span class="dots"><span></span><span></span><span></span></span>';

  inputBar = new InputBar(onSend, onCommand);
  const inputBarEl = inputBar.getElement();

  chatArea.appendChild(headerEl);
  chatArea.appendChild(chatViewEl);
  chatArea.appendChild(thinkingEl);
  chatArea.appendChild(inputBarEl);

  el.appendChild(convPanelEl);
  el.appendChild(chatArea);

  // Load current conversation
  loadConversation();

  return el;
}

// ── Conversation switching ──

async function onConvSelected(convId: number | null): Promise<void> {
  if (convId === null) {
    // Home
    state.currentConvId = null;
    state.chatType = null;
    state.recipient = null;
    setScreen("project");
    return;
  }
  if (convId === state.currentConvId) return;

  const wasSim = state.simMode;
  state.currentConvId = convId;
  const project = state.project!.name;

  // Fetch conversation type
  try {
    const conv = await getConversation(convId, project);
    if ("error" in conv) return;
    state.chatType = conv.chat_type;
    state.simMode = state.simConvIds.has(convId);

    // Inherit sim mode from parent context
    if (wasSim && conv.chat_type === "private" && !state.simMode) {
      state.simMode = true;
      state.simConvIds.add(convId);
    }

    // Set recipient for private chats
    if (conv.chat_type === "private") {
      for (const p of conv.participants) {
        if (p.name !== state.user?.name) {
          const { users } = await listUsers(project);
          const found = users.find(u => u.name === p.name);
          if (found) state.recipient = found;
          break;
        }
      }
    }

    loadConversation();
    refreshConvPanel();
  } catch (e) {
    saveAndShow(`[ERROR] 切换会话失败: ${e}`);
  }
}

async function loadConversation(): Promise<void> {
  if (!state.currentConvId || !chatView) return;
  const project = state.project!.name;
  const convId = state.currentConvId;

  try {
    const conv = await getConversation(convId, project);
    if ("error" in conv) return;

    const typeLabels: Record<string, string> = { group: "群聊", private: "私聊", llm: "LLM" };
    const prefix = typeLabels[conv.chat_type] || "";
    let title = prefix ? `[${prefix}] ${conv.topic}` : conv.topic;
    if (title.length > 60) title = title.slice(0, 57) + "...";
    headerEl.textContent = title;

    chatView.clear();
    chatView.loadMessages(conv.messages, state.user!.id, onContactClick);
  } catch (e) {
    console.error("Load conversation failed:", e);
  }
}

function refreshConvPanel(): void {
  if (!convPanelEl || !state.user) return;
  const newPanel = renderConversationPanel(onConvSelected);
  convPanelEl.replaceWith(newPanel);
  convPanelEl = newPanel;
}

// ── Send / Command ──

async function onSend(content: string): Promise<void> {
  if (!state.currentConvId || !state.user) return;
  const convId = state.currentConvId;
  const uid = state.user.id;
  const uname = state.user.name;
  const project = state.project!.name;

  // Save + display
  try {
    await sendMessage(convId, uid, content, project);
  } catch (e) { /* continue */ }
  chatView.addMessage(uname, content, true);

  const ct = state.chatType || "private";

  if (ct === "llm") {
    triggerLLMResponse(content);
  } else if (ct === "group" && state.simMode) {
    triggerGroupSim();
  } else if (ct === "private" && state.simMode) {
    triggerPrivateSim();
  }
}

async function onCommand(text: string): Promise<void> {
  const parts = text.split(/\s+/);
  const cmd = parts[0].toLowerCase();
  const args = parts.slice(1).join(" ");
  const convId = state.currentConvId;
  const uid = state.user!.id;
  const uname = state.user!.name;
  const project = state.project!.name;

  // Save command to conversation
  if (convId) {
    try { await sendMessage(convId, uid, text, project); } catch (e) { /* ok */ }
    chatView.addMessage(uname, text, true);
  }

  switch (cmd) {
    case "/exit": setScreen("project"); break;
    case "/sync": cmdSync(); break;
    case "/history": loadConversation(); break;
    case "/ask": args ? cmdAsk(args) : saveAndShow("用法: /ask <问题>"); break;
    case "/send": args ? cmdSend(args) : saveAndShow("用法: /send <消息>"); break;
    case "/commit": args ? cmdCommit(args) : saveAndShow("用法: /commit <内容>"); break;
    case "/rag_mode": cmdRagMode(args); break;
    case "/graph": cmdGraph(); break;
    case "/build_graph": cmdBuildGraph(); break;
    case "/inbox": cmdInbox(); break;
    case "/kb": cmdKb(); break;
    case "/users":
    case "/members": cmdUsers(); break;
    case "/help": cmdHelp(); break;
    default: saveAndShow(`未知命令: ${cmd}。输入 /help 查看可用命令。`);
  }
}

function saveAndShow(text: string): void {
  const convId = state.currentConvId;
  const uid = state.user?.id;
  const project = state.project?.name;
  if (convId && uid && project) {
    sendMessage(convId, uid, `[SYS] ${text}`, project).catch(() => {});
  }
  chatView.addSystemMessage(text);
}

// ── LLM response ──

async function triggerLLMResponse(userMessage: string): Promise<void> {
  const project = state.project!.name;
  showThinking("LLM");
  inputBar.disable();

  try {
    const system = `你是项目"${project}"的AI助手。回答简洁、专业、有帮助。用中文回复。`;
    const result = await llmChat(system, userMessage, project);
    hideThinking();
    if ("error" in result) {
      saveAndShow(`[ERROR] LLM 调用失败: ${result.error}`);
      return;
    }
    const reply = result.reply;
    if (state.currentConvId && state.user) {
      try { await sendMessage(state.currentConvId, state.user.id, `[LLM] ${reply}`, project); } catch (e) { /* ok */ }
    }
    chatView.addMessage("LLM", reply, false);
  } catch (e) {
    hideThinking();
    saveAndShow(`[ERROR] LLM 调用失败: ${e}`);
  }
  inputBar.enable();
  inputBar.focus();
}

// ── Group simulation ──

async function triggerGroupSim(): Promise<void> {
  const project = state.project!.name;
  const convId = state.currentConvId!;
  showThinking("组员");
  inputBar.disable();

  try {
    const { messages } = await getMessages(convId, project);
    const history = messages.map(m => ({ name: m.sender_name, message: m.content }));
    const lastContent = messages.length > 0 ? messages[messages.length - 1].content : "";

    // Stage 1: LLM simulation
    const result = await simGroup(history, lastContent, project);
    hideThinking();

    if ("error" in result) {
      saveAndShow(`[ERROR] LLM 调用失败: ${result.error}`);
      inputBar.enable();
      inputBar.focus();
      return;
    }

    const responses = result.responses;
    const agentTasks: { name: string; taskDesc: string; persona: string }[] = [];
    const characters = await ensureCharacters();

    for (const r of responses) {
      const name = r.name;
      const msg = r.message;
      if (!name || !msg) continue;

      // Find user in db via API
      const { users } = await listUsers(project);
      const charUser = users.find(u => u.name === name);
      if (charUser) {
        try { await sendMessage(convId, charUser.id, msg, project); } catch (e) { /* ok */ }
      }
      chatView.addMessage(name, msg, false);

      // Knowledge
      if (r.knowledge && typeof r.knowledge === "string" && r.knowledge.trim()) {
        try {
          const kr = await commitKnowledge(r.knowledge, name, project);
          if ("knowledge_id" in kr) {
            saveAndShow(`[已自动存入知识库: ${r.knowledge.slice(0, 60)}...]`);
          }
        } catch (e) {
          saveAndShow(`[知识存储失败: ${e}]`);
        }
      }

      // Agent task
      if (r.agent_task && r.agent_task.task) {
        const taskDesc = r.agent_task.task;
        const persona = characters[name]?.persona || "";
        agentTasks.push({ name, taskDesc, persona });
        saveAndShow(`${name} 正在执行任务: ${taskDesc}`);
      }
    }

    if (agentTasks.length > 0) {
      showThinking("Agent执行");
      state.agentPending = agentTasks.length;
      runAgentTasksParallel(agentTasks, history);
    } else {
      inputBar.enable();
      inputBar.focus();
    }
  } catch (e) {
    hideThinking();
    saveAndShow(`[ERROR] LLM 调用失败: ${e}`);
    inputBar.enable();
    inputBar.focus();
  }
}

function runAgentTasksParallel(
  tasks: { name: string; taskDesc: string; persona: string }[],
  history: { name: string; message: string }[],
): void {
  const project = state.project!.name;

  tasks.forEach(({ name, taskDesc, persona }) => {
    (async () => {
      // Create live log panel in the chat
      const logHandle = chatView.addAgentLog(name, taskDesc);

      let taskResult: string;
      try {
        const workspace = `projects/${state.project!.name}`;
        const startResult = await simAgentExecute(name, taskDesc, workspace, project);
        if ("error" in startResult) {
          taskResult = `[Agent 启动失败: ${startResult.error}]`;
          logHandle.setStatus("error", startResult.error);
          logHandle.updateMessages([]);
        } else {
          // Poll for live status
          taskResult = await pollAgentStatus(name, project, logHandle);
        }
      } catch (e) {
        taskResult = `[Agent 执行失败: ${e}]`;
        logHandle.setStatus("error", String(e));
      }

      // Generate report
      let report: AgentReport;
      try {
        const reportResult = await simAgentReport(name, persona, taskDesc, taskResult, history, project);
        report = "report" in reportResult ? reportResult.report : { name, message: `任务执行完成。\n\n${taskResult.slice(0, 500)}`, knowledge: null };
      } catch (e) {
        report = { name, message: `任务执行完成。\n\n${taskResult.slice(0, 500)}`, knowledge: null };
      }

      onAgentReport(name, report);
    })();
  });
}

async function pollAgentStatus(
  charName: string,
  project: string,
  logHandle: AgentLogHandle,
): Promise<string> {
  const maxWait = 600_000; // 10 minutes max (in ms)
  const pollInterval = 2000; // 2s between polls
  let elapsed = 0;

  while (elapsed < maxWait) {
    await new Promise(r => setTimeout(r, pollInterval));
    elapsed += pollInterval;

    try {
      const status: AgentStatus | { status: string; messages: [] } = await simAgentStatus(charName, project);

      if ("character_name" in status) {
        logHandle.setStatus(status.status, status.error);
        logHandle.updateMessages(status.messages);

        if (status.status === "done") {
          return status.result || "[Agent 无结果]";
        }
        if (status.status === "error") {
          return status.error || "[Agent 执行错误]";
        }
        if (status.status === "timeout") {
          return "[Agent 超时]";
        }
      }
    } catch (e) {
      // Polling error, continue waiting
    }
  }

  logHandle.setStatus("timeout");
  return "[Agent 超时] 任务执行超过时间限制。";
}

async function onAgentReport(name: string, report: AgentReport): Promise<void> {
  const project = state.project!.name;
  const convId = state.currentConvId!;
  const reportMsg = report.message;

  if (reportMsg) {
    const { users } = await listUsers(project);
    const charUser = users.find(u => u.name === name);
    if (charUser) {
      try { await sendMessage(convId, charUser.id, reportMsg, project); } catch (e) { /* ok */ }
    }
    chatView.addMessage(name, reportMsg, false);

    if (report.knowledge && typeof report.knowledge === "string" && report.knowledge.trim()) {
      try {
        const kr = await commitKnowledge(report.knowledge, name, project);
        if ("knowledge_id" in kr) {
          saveAndShow(`[已自动存入知识库: ${report.knowledge.slice(0, 60)}...]`);
        }
      } catch (e) {
        saveAndShow(`[知识存储失败: ${e}]`);
      }
    }
  }

  state.agentPending -= 1;
  if (state.agentPending <= 0) {
    hideThinking();
    inputBar.enable();
    inputBar.focus();
  }
}

// ── Private simulation ──

async function triggerPrivateSim(): Promise<void> {
  if (!state.recipient) return;
  const project = state.project!.name;
  const convId = state.currentConvId!;
  const charName = state.recipient.name;
  const characters = await ensureCharacters();
  const persona = characters[charName]?.persona || "";

  showThinking(charName);
  inputBar.disable();

  try {
    // Build merged history from group + private
    const privateMsgs = await getMessages(convId, project);
    const groupCid = (await getOrCreateGroup(project)).conversation_id;
    const groupMsgs = await getMessages(groupCid, project);

    const seen = new Set<number>();
    const merged: { id: number; name: string; message: string; created_at: string }[] = [];
    for (const m of [...groupMsgs.messages, ...privateMsgs.messages]) {
      if (!seen.has(m.id)) {
        seen.add(m.id);
        merged.push({ id: m.id, name: m.sender_name, message: m.content, created_at: m.created_at });
      }
    }
    merged.sort((a, b) => a.created_at.localeCompare(b.created_at));
    const history = merged.map(m => ({ name: m.name, message: m.message }));
    const lastContent = privateMsgs.messages.length > 0
      ? privateMsgs.messages[privateMsgs.messages.length - 1].content
      : "";

    // Stage 1
    const result = await simPrivate(charName, persona, history, lastContent, project);
    hideThinking();

    if ("error" in result) {
      saveAndShow(`[ERROR] LLM 调用失败: ${result.error}`);
      inputBar.enable();
      inputBar.focus();
      return;
    }

    const response = result.response;
    if (!response) {
      saveAndShow(`[ERROR] ${charName} LLM 响应解析失败，请重试`);
      inputBar.enable();
      inputBar.focus();
      return;
    }

    if (response.message) {
      try { await sendMessage(convId, state.recipient!.id, response.message, project); } catch (e) { /* ok */ }
      chatView.addMessage(charName, response.message, false);

      if (response.knowledge && typeof response.knowledge === "string" && response.knowledge.trim()) {
        try {
          const kr = await commitKnowledge(response.knowledge, charName, project);
          if ("knowledge_id" in kr) {
            saveAndShow(`[已自动存入知识库: ${response.knowledge.slice(0, 60)}...]`);
          }
        } catch (e) {
          saveAndShow(`[知识存储失败: ${e}]`);
        }
      }
    }

    if (response.agent_task && response.agent_task.task) {
      const taskDesc = response.agent_task.task;
      showThinking("Agent执行");

      // Stage 2: Agent execution with live log
      const logHandle = chatView.addAgentLog(charName, taskDesc);
      let taskResult: string;
      try {
        const workspace = `projects/${state.project!.name}`;
        const startResult = await simAgentExecute(charName, taskDesc, workspace, project);
        if ("error" in startResult) {
          taskResult = `[Agent 启动失败: ${startResult.error}]`;
          logHandle.setStatus("error", startResult.error);
        } else {
          taskResult = await pollAgentStatus(charName, project, logHandle);
        }
      } catch (e) {
        taskResult = `[Agent 执行失败: ${e}]`;
        logHandle.setStatus("error", String(e));
      }

      hideThinking();

      let report: AgentReport;
      try {
        const reportResult = await simAgentReport(charName, persona, taskDesc, taskResult, history, project);
        report = "report" in reportResult ? reportResult.report : { name: charName, message: `任务执行完成。\n\n${taskResult.slice(0, 500)}`, knowledge: null };
      } catch (e) {
        report = { name: charName, message: `任务执行完成。\n\n${taskResult.slice(0, 500)}`, knowledge: null };
      }

      if (report.message) {
        try { await sendMessage(convId, state.recipient!.id, report.message, project); } catch (e) { /* ok */ }
        chatView.addMessage(charName, report.message, false);

        if (report.knowledge && typeof report.knowledge === "string" && report.knowledge.trim()) {
          try {
            const kr = await commitKnowledge(report.knowledge, charName, project);
            if ("knowledge_id" in kr) {
              saveAndShow(`[已自动存入知识库: ${report.knowledge.slice(0, 60)}...]`);
            }
          } catch (e) {
            saveAndShow(`[知识存储失败: ${e}]`);
          }
        }
      }
    }

    inputBar.enable();
    inputBar.focus();
  } catch (e) {
    hideThinking();
    saveAndShow(`[ERROR] 私聊模拟失败: ${e}`);
    inputBar.enable();
    inputBar.focus();
  }
}

// ── Contact click ──

async function onContactClick(contact: Contact): Promise<void> {
  const name = contact.name;
  const project = state.project!.name;
  const uid = state.user!.id;

  try {
    const { users } = await listUsers(project);
    const recipient = users.find(u => u.name === name);
    if (!recipient) {
      saveAndShow(`用户 '${name}' 不存在。`);
      return;
    }

    const { conversation_id } = await getOrCreatePrivate(uid, recipient.id, project);
    state.currentConvId = conversation_id;
    state.chatType = "private";
    state.recipient = recipient;
    if (state.simMode) {
      state.simConvIds.add(conversation_id);
    }
    loadConversation();
    refreshConvPanel();
  } catch (e) {
    saveAndShow(`[ERROR] 切换失败: ${e}`);
  }
}

// ── Slash command implementations ──

async function cmdSync(): Promise<void> {
  const project = state.project!.name;
  const convId = state.currentConvId!;
  const uname = state.user!.name;
  showThinking("同步");

  try {
    const result = await syncConversation(convId, uname, project);
    hideThinking();
    if (result.error) {
      saveAndShow(`[ERROR] ${result.error}`);
    } else if (result.knowledge_id) {
      saveAndShow(`[OK] 已同步 (Knowledge ID: ${result.knowledge_id})`);
      const preview = String(result.summary || "").slice(0, 200);
      if (preview) saveAndShow(`摘要: ${preview}...`);
    } else {
      saveAndShow(String(result.message || "Sync complete."));
      if (result.errors && Array.isArray(result.errors)) {
        for (const e of result.errors) saveAndShow(`  [WARN] ${e}`);
      }
    }
  } catch (e) {
    hideThinking();
    saveAndShow(`[ERROR] 同步失败: ${e}`);
  }
}

async function cmdAsk(question: string): Promise<void> {
  const project = state.project!.name;
  const uname = state.user!.name;
  const uid = state.user!.id;
  const convId = state.currentConvId!;
  showThinking("知识库搜索");
  inputBar.disable();

  try {
    const result = await llmAsk(question, uname, project);
    hideThinking();
    saveAndShow(`[ASK] ${question}`);

    if (result.found) {
      const confidenceLabels: Record<string, string> = { high: "高", medium: "中", low: "低" };
      const confText = confidenceLabels[result.confidence] || "中";
      saveAndShow(`置信度: ${confText} | 基于 ${(result.entries || []).length} 条知识`);

      if (result.answer) {
        try { await sendMessage(convId, uid, `[KB] ${result.answer}`, project); } catch (e) { /* ok */ }
        chatView.addMessage("知识库", result.answer, false, "kb");
      }
      if (result.missing_info) {
        saveAndShow(`待补充: ${result.missing_info}`);
      }

      const contacts = result.suggested_contacts || [];
      if (contacts.length > 0) {
        showContactsInline(contacts);
      } else if (result.missing_info && contacts.length === 0) {
        saveAndShow("知识库无相关联系人推荐，可尝试 /ask 更具体的问题。");
      }
    } else {
      saveAndShow(result.message || "未找到相关知识。");
      const contacts = result.suggested_contacts || [];
      if (contacts.length > 0) {
        saveAndShow("基于知识图谱的推荐联系人:");
        showContactsInline(contacts);
      } else {
        saveAndShow("正在分析谁可能了解此信息...");
        try {
          // Chain LLM call
          showThinking("分析联系人");
          const llmResult = await suggestContacts(question, uname, project);
          hideThinking();
          saveAndShow(llmResult.suggestion || "");
          const llmContacts = llmResult.suggested_contacts || [];
          if (llmContacts.length > 0) {
            saveAndShow("基于角色分析的推荐联系人（仅供参考）:");
            showContactsInline(llmContacts);
          } else {
            saveAndShow("未找到相关联系人。");
          }
        } catch (e) {
          hideThinking();
          saveAndShow(`[ERROR] ${e}`);
        }
      }
    }
  } catch (e) {
    hideThinking();
    saveAndShow(`[ERROR] ${e}`);
  }
  inputBar.enable();
  inputBar.focus();
}

function showContactsInline(contacts: Contact[]): void {
  for (const c of contacts) {
    const convId = state.currentConvId;
    const uid = state.user?.id;
    const project = state.project?.name;
    if (convId && uid && project) {
      const json = JSON.stringify(c);
      sendMessage(convId, uid, `[CONTACT] ${json}`, project).catch(() => {});
    }
    chatView.addContactBubble(c, onContactClick);
  }
}

async function cmdSend(content: string): Promise<void> {
  const project = state.project!.name;
  const uname = state.user!.name;
  showThinking("路由分析");
  inputBar.disable();

  try {
    const result = await llmRoute(uname, content, project);
    hideThinking();

    if (result.error) {
      saveAndShow(`[ERROR] ${result.error}`);
      inputBar.enable();
      inputBar.focus();
      return;
    }

    const routes = result.routes || [];
    if (!routes.length) {
      saveAndShow("No recipients identified. Message stored only.");
      inputBar.enable();
      inputBar.focus();
      return;
    }

    let preview = `Intent: ${result.intent}\nRoutes (${routes.length}):`;
    for (const r of routes) {
      preview += `\n  → ${r.recipient}: ${r.summary.slice(0, 80)}`;
    }
    saveAndShow(`[SEND] 路由预览:\n${preview}`);

    const confirmed = await showConfirmDialog(preview, "确认发送?");
    if (confirmed) {
      const routeIds = routes.map(r => r.route_id);
      const confirmResult = await confirmRoutes(uname, routeIds, project);
      saveAndShow(`[OK] ${confirmResult.confirmed} routes confirmed and sent.`);

      // Deliver to private chats
      const senderUser = state.user!;
      for (const r of routes) {
        const { users } = await listUsers(project);
        const recipient = users.find(u => u.name === r.recipient);
        if (recipient) {
          try {
            const { conversation_id } = await getOrCreatePrivate(senderUser.id, recipient.id, project);
            await sendMessage(conversation_id, senderUser.id, `[来自 ${uname} 的路由消息] ${r.summary}`, project);
          } catch (e) { /* ok */ }
        }
      }
    } else {
      saveAndShow("[!] Discarded.");
    }
  } catch (e) {
    hideThinking();
    saveAndShow(`[ERROR] ${e}`);
  }
  inputBar.enable();
  inputBar.focus();
}

async function cmdCommit(content: string): Promise<void> {
  const project = state.project!.name;
  const uname = state.user!.name;

  try {
    const result = await commitKnowledge(content, uname, project);
    if ("error" in result) {
      saveAndShow(`[ERROR] ${result.error}`);
    } else {
      saveAndShow(`[OK] Knowledge committed (ID: ${result.knowledge_id})`);
    }
  } catch (e) {
    saveAndShow(`[ERROR] ${e}`);
  }
}

async function cmdRagMode(args: string): Promise<void> {
  const project = state.project!.name;
  if (!args) {
    const result = await getConfig("rag_mode", project);
    const current = result.value || "vector";
    let graphStats = "";
    if (current === "graph") {
      try {
        const gs = await getGraphStats(project);
        if (!("error" in gs)) {
          graphStats = ` | 实体:${gs.entities} 关系边:${gs.relations} 社区:${gs.communities}`;
        }
      } catch (e) { /* ok */ }
    }
    saveAndShow(`当前 RAG 模式: ${current}${graphStats}`);
    saveAndShow("用法: /rag_mode vector | /rag_mode graph");
    return;
  }

  const mode = args.trim().toLowerCase();
  if (mode !== "vector" && mode !== "graph") {
    saveAndShow(`无效模式 '${mode}'。可选: vector | graph`);
    return;
  }

  await setConfig("rag_mode", mode, project);
  saveAndShow(`[OK] RAG 模式已切换为: ${mode}`);
}

async function cmdGraph(): Promise<void> {
  const project = state.project!.name;
  try {
    const gs = await getGraphStats(project);
    if ("error" in gs) {
      saveAndShow("Graph data not available.");
      return;
    }
    saveAndShow(`知识图谱状态: 实体 ${gs.entities} | 关系边 ${gs.relations} | 社区 ${gs.communities}`);
    for (const comm of (gs.community_list || []).slice(0, 5)) {
      saveAndShow(`  [${comm.label}] ${comm.summary}`);
      if (comm.contributors.length > 0) {
        saveAndShow(`    核心贡献者: ${comm.contributors.join(", ")}`);
      }
    }
  } catch (e) {
    saveAndShow(`[ERROR] ${e}`);
  }
}

async function cmdBuildGraph(): Promise<void> {
  const project = state.project!.name;
  showThinking("构建知识图谱");
  inputBar.disable();
  saveAndShow("正在从现有知识库构建知识图谱...");

  try {
    const result = await buildGraph(project);
    hideThinking();
    if ("error" in result) {
      saveAndShow(`[ERROR] 图谱构建失败: ${result.error}`);
    } else {
      saveAndShow(`[OK] 图谱构建完成: 实体 ${result.entities} | 关系边 ${result.relations} | 社区 ${result.communities}`);
    }
  } catch (e) {
    hideThinking();
    saveAndShow(`[ERROR] 图谱构建失败: ${e}`);
  }
  inputBar.enable();
  inputBar.focus();
}

async function cmdInbox(): Promise<void> {
  const project = state.project!.name;
  const uname = state.user!.name;

  try {
    const result = await getInbox(uname, project);
    if ("error" in result) {
      saveAndShow(`[ERROR] ${result.error}`);
      return;
    }
    const pending = result.pending || [];
    if (!pending.length) {
      saveAndShow("Inbox is empty.");
      return;
    }
    saveAndShow(`Inbox (${pending.length} pending):`);
    for (const r of pending as any[]) {
      saveAndShow(`  #${r.route_id} | From: ${r.sender} | ${(r.created_at || "").slice(0, 19)}\n  ${(r.summary || "").slice(0, 120)}`);
    }
  } catch (e) {
    saveAndShow(`[ERROR] ${e}`);
  }
}

async function cmdKb(): Promise<void> {
  const project = state.project!.name;
  try {
    const result = await listKnowledge(20, project);
    if (!result.entries.length) {
      saveAndShow("Knowledge base is empty.");
      return;
    }
    saveAndShow(`Knowledge base (${result.entries.length} entries):`);
    for (const e of result.entries) {
      saveAndShow(`  [#${e.id}] [${e.source_type}] by ${e.submitter} | ${(e.created_at || "").slice(0, 19)}\n  ${(e.content || "").slice(0, 140)}`);
    }
  } catch (e) {
    saveAndShow(`[ERROR] ${e}`);
  }
}

async function cmdUsers(): Promise<void> {
  const project = state.project!.name;
  try {
    const { users } = await listUsers(project);
    saveAndShow(`Project members (${users.length}):`);
    for (const u of users) {
      const admin = u.is_admin ? " [管理员]" : "";
      saveAndShow(`  [${u.id}] ${u.name} (${u.role})${admin}`);
    }
  } catch (e) {
    saveAndShow(`[ERROR] ${e}`);
  }
}

function cmdHelp(): void {
  saveAndShow(
    "可用命令:\n" +
    "  /send <消息>    经LLM路由发送消息给项目成员\n" +
    "  /ask <问题>     RAG查询知识库\n" +
    "  /commit <内容>   提交知识到知识库\n" +
    "  /sync           同步当前对话至知识库\n" +
    "  /rag_mode [mode] 查看/切换RAG模式 (vector|graph)\n" +
    "  /graph          查看知识图谱状态\n" +
    "  /build_graph    从现有知识库构建图索引+社区检测\n" +
    "  /inbox          查看待处理消息\n" +
    "  /kb             查看知识库条目\n" +
    "  /users          查看项目成员\n" +
    "  /history        刷新聊天历史\n" +
    "  /help           显示此帮助\n" +
    "  /exit           返回主菜单"
  );
}

// ── Thinking indicator ──

let thinkingTimer: number | null = null;
let thinkingDots = 0;

function showThinking(name: string): void {
  thinkingDots = 0;
  thinkingEl.style.display = "flex";
  updateThinking(name);
  thinkingTimer = window.setInterval(() => updateThinking(name), 400);
}

function updateThinking(name: string): void {
  thinkingDots = (thinkingDots + 1) % 4;
  const dots = ".".repeat(thinkingDots) + " ".repeat(3 - thinkingDots);
  thinkingEl.innerHTML = `<span style="margin-right:4px;">${escapeHtml(name)}${dots}</span>`;
}

function hideThinking(): void {
  if (thinkingTimer !== null) {
    clearInterval(thinkingTimer);
    thinkingTimer = null;
  }
  thinkingEl.style.display = "none";
}

// ── Confirm dialog ──

function showConfirmDialog(text: string, title: string): Promise<boolean> {
  return new Promise((resolve) => {
    const overlay = document.createElement("div");
    overlay.className = "confirm-dialog";
    overlay.innerHTML = `
      <div class="dialog-content">
        <h3>${escapeHtml(title)}</h3>
        <div class="confirm-text">${escapeHtml(text)}</div>
        <div class="confirm-buttons">
          <button class="btn-small" id="confirm-no">取消</button>
          <button class="btn btn-primary" style="width:auto;display:inline-block;" id="confirm-yes">确认</button>
        </div>
      </div>
    `;
    document.body.appendChild(overlay);

    overlay.querySelector("#confirm-yes")!.addEventListener("click", () => {
      overlay.remove();
      resolve(true);
    });
    overlay.querySelector("#confirm-no")!.addEventListener("click", () => {
      overlay.remove();
      resolve(false);
    });
  });
}
