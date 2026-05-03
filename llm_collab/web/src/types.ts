// ── Data types matching the Python backend ──

export interface Project {
  name: string;
  created_at: string;
  description: string;
}

export interface User {
  id: number;
  name: string;
  role: string;
  is_admin: boolean;
}

export interface Conversation {
  id: number;
  topic: string;
  created_at: string;
  chat_type: "group" | "private" | "llm";
}

export interface ConversationFull {
  id: number;
  topic: string;
  created_by: number;
  created_at: string;
  chat_type: string;
  participants: { name: string; role: string }[];
  messages: Message[];
}

export interface Message {
  id: number;
  content: string;
  created_at: string;
  sender_id: number;
  sender_name: string;
}

export interface Contact {
  name: string;
  reason: string;
  evidence: string;
  role: string;
}

export interface SimResponse {
  name: string;
  message: string;
  knowledge: string | null;
  agent_task: { task: string } | null;
}

export interface AgentReport {
  name: string;
  message: string;
  knowledge: string | null;
}

export interface RouteResult {
  intent: string;
  routes: { route_id: number; recipient: string; summary: string }[];
  knowledge_update?: string;
  summary_differs?: boolean;
  message_id?: number;
  error?: string;
}

export interface AskResult {
  found: boolean;
  confidence: string;
  answer: string;
  message: string;
  missing_info?: string;
  entries?: unknown[];
  suggested_contacts?: Contact[];
  error?: string;
}

export interface GraphStats {
  entities: number;
  relations: number;
  communities: number;
  community_list: { id: number; label: string; summary: string; contributors: string[] }[];
}

export interface AgentStatus {
  character_name: string;
  task: string;
  status: "starting" | "running" | "done" | "error" | "timeout" | "not_found";
  session_id: string | null;
  messages: AgentMessage[];
  result: string | null;
  error: string | null;
  started_at: number;
}

export interface AgentMessage {
  role: string;
  type: "text" | "reasoning" | "tool" | "step" | "agent" | "subtask" | "retry" | "snapshot" | "patch";
  content?: string;
  tool?: string;
  tool_status?: string;   // pending | running | completed | error
  tool_input?: string;
  tool_output?: string;
  tool_error?: string;
  tool_title?: string;
}

export type AppScreen = "project" | "setup" | "chat";

export interface CharacterConfig {
  name: string;
  role: string;
  persona: string;
  enabled: boolean;
}
