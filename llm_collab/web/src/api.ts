import type {
  Project, User, Conversation, ConversationFull, Message,
  Contact, SimResponse, AgentReport, AgentStatus, RouteResult, AskResult, GraphStats,
  CharacterConfig,
} from "./types";

const BASE = "/api";

async function req<T>(method: string, path: string, body?: unknown, project?: string): Promise<T> {
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (project) headers["x-project"] = encodeURIComponent(project);
  const res = await fetch(BASE + path, {
    method,
    headers,
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: res.statusText }));
    throw new Error(err.error || `HTTP ${res.status}`);
  }
  return res.json();
}

// ── Projects ──
export async function listProjects(): Promise<{ projects: Project[] }> {
  return req("GET", "/projects");
}
export async function createProject(name: string, description = ""): Promise<{ status: string; project: string } | { error: string }> {
  return req("POST", "/projects", { name, description });
}
export async function selectProject(name: string): Promise<{ status: string; project: string }> {
  return req("POST", "/projects/select", { name });
}
export async function setupProject(body: { name: string; admin_name: string; sim_enabled: boolean; characters: CharacterConfig[] }): Promise<{ status: string; project: string; conversation_id: number; admin_user_id: number; admin_user_name: string } | { error: string }> {
  return req("POST", "/projects/setup", body);
}
export async function getProjectConfig(name: string): Promise<{ sim_enabled: boolean; admin_user_id: number; admin_user_name: string } | { error: string }> {
  return req("GET", `/projects/${encodeURIComponent(name)}/config`);
}

// ── Users ──
export async function listUsers(project: string): Promise<{ users: User[] }> {
  return req("GET", "/users", undefined, project);
}

// ── Conversations ──
export async function listConversations(userId: number, project: string): Promise<{ conversations: Conversation[] }> {
  return req("GET", `/conversations?user_id=${userId}`, undefined, project);
}
export async function getConversation(convId: number, project: string): Promise<ConversationFull | { error: string }> {
  return req("GET", `/conversations/${convId}`, undefined, project);
}
export async function getMessages(convId: number, project: string): Promise<{ messages: Message[] }> {
  return req("GET", `/conversations/${convId}/messages`, undefined, project);
}
export async function sendMessage(convId: number, senderId: number, content: string, project: string): Promise<{ status: string; message_id: number }> {
  return req("POST", `/conversations/${convId}/messages`, { sender_id: senderId, content }, project);
}
export async function getOrCreateGroup(project: string): Promise<{ conversation_id: number }> {
  return req("POST", "/conversations/group", {}, project);
}
export async function getOrCreatePrivate(userA: number, userB: number, project: string): Promise<{ conversation_id: number }> {
  return req("POST", "/conversations/private", { user_a_id: userA, user_b_id: userB }, project);
}
export async function getOrCreateLLM(userId: number, project: string): Promise<{ conversation_id: number }> {
  return req("POST", "/conversations/llm", { user_id: userId }, project);
}

// ── LLM ──
export async function llmChat(system: string, message: string, project: string): Promise<{ reply: string } | { error: string }> {
  return req("POST", "/llm/chat", { system, message }, project);
}
export async function llmRoute(senderName: string, content: string, project: string): Promise<RouteResult> {
  return req("POST", "/llm/route", { sender_name: senderName, content }, project);
}
export async function confirmRoutes(senderName: string, routeIds: number[], project: string): Promise<{ status: string; confirmed: number }> {
  return req("POST", "/llm/route/confirm", { sender_name: senderName, route_ids: routeIds }, project);
}
export async function llmAsk(question: string, userName: string, project: string): Promise<AskResult> {
  return req("POST", "/llm/ask", { question, user_name: userName }, project);
}
export async function suggestContacts(question: string, userName: string, project: string): Promise<{ suggestion: string; suggested_contacts: Contact[] }> {
  return req("POST", "/llm/suggest-contacts", { question, user_name: userName }, project);
}
export async function commitKnowledge(content: string, userName: string, project: string): Promise<{ knowledge_id: number } | { error: string }> {
  return req("POST", "/llm/commit", { content, user_name: userName }, project);
}
export async function syncConversation(convId: number, userName: string, project: string): Promise<Record<string, unknown>> {
  return req("POST", `/sync/${convId}`, { user_name: userName }, project);
}
export async function getInbox(userName: string, project: string): Promise<{ pending: unknown[] } | { error: string }> {
  return req("GET", `/inbox?user_name=${encodeURIComponent(userName)}`, undefined, project);
}

// ── Simulator ──
export async function simGroup(history: { name: string; message: string }[], lastMessage: string, project: string, adminName?: string): Promise<{ responses: SimResponse[] } | { error: string }> {
  return req("POST", "/sim/group", { history, last_message: lastMessage, admin_name: adminName || "管理员" }, project);
}
export async function simPrivate(charName: string, persona: string, history: { name: string; message: string }[], userMessage: string, project: string, adminName?: string): Promise<{ response: SimResponse } | { error: string }> {
  return req("POST", "/sim/private", { character_name: charName, persona, history, user_message: userMessage, admin_name: adminName || "管理员" }, project);
}
export async function simAgentReport(charName: string, persona: string, task: string, result: string, context: { name: string; message: string }[] | null, project: string, adminName?: string): Promise<{ report: AgentReport } | { error: string }> {
  return req("POST", "/sim/agent-report", { character_name: charName, persona, task, result, context, admin_name: adminName || "管理员" }, project);
}
export async function simAgentExecute(charName: string, task: string, workspace: string, persona: string, context: { name: string; message: string }[] | null, project: string): Promise<{ status: string; character_name: string } | { error: string }> {
  return req("POST", "/sim/agent-execute", { character_name: charName, task, workspace, persona, context }, project);
}
export async function simAgentStatus(charName: string, project: string): Promise<AgentStatus | { status: string; messages: [] }> {
  return req("GET", `/sim/agent-status/${encodeURIComponent(charName)}`, undefined, project);
}
export async function simSetWorkspace(workspace: string, project: string): Promise<{ status: string }> {
  return req("POST", `/sim/set-workspace?workspace=${encodeURIComponent(workspace)}`, {}, project);
}
export async function getCharacters(project: string): Promise<{ characters: Record<string, { role: string; persona: string }>; members: string[] }> {
  return req("GET", "/sim/characters", undefined, project);
}

// ── Knowledge & Graph ──
export async function listKnowledge(limit: number, project: string): Promise<{ entries: { id: number; content: string; source_type: string; created_at: string; submitter: string }[] }> {
  return req("GET", `/knowledge?limit=${limit}`, undefined, project);
}
export async function getConfig(key: string, project: string): Promise<{ key: string; value: string | null }> {
  return req("GET", `/config/${key}`, undefined, project);
}
export async function setConfig(key: string, value: string, project: string): Promise<{ status: string }> {
  return req("PUT", `/config/${key}`, { value }, project);
}
export async function getGraphStats(project: string): Promise<GraphStats | { error: string }> {
  return req("GET", "/graph", undefined, project);
}
export async function buildGraph(project: string): Promise<{ status: string; indexed: number; communities: number; entities: number; relations: number } | { error: string }> {
  return req("POST", "/graph/build", {}, project);
}
