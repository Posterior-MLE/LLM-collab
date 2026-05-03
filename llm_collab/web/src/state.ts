import type { Project, User, Conversation, ChatMode, AppScreen } from "./types";

// ── Central application state ──

export interface AppState {
  screen: AppScreen;
  project: Project | null;
  user: User | null;
  mode: ChatMode;
  simMode: boolean;
  simConvIds: Set<number>;
  currentConvId: number | null;
  chatType: string | null;
  recipient: User | null;
  agentPending: number;
}

export const state: AppState = {
  screen: "project",
  project: null,
  user: null,
  mode: "llm",
  simMode: false,
  simConvIds: new Set(),
  currentConvId: null,
  chatType: null,
  recipient: null,
  agentPending: 0,
};

type Listener = () => void;
const listeners: Set<Listener> = new Set();

export function subscribe(fn: Listener): () => void {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

export function notify(): void {
  for (const fn of listeners) fn();
}

export function setScreen(screen: AppScreen): void {
  state.screen = screen;
  notify();
}

export function setProject(project: Project): void {
  state.project = project;
  notify();
}

export function setUser(user: User): void {
  state.user = user;
  notify();
}

export function setMode(mode: ChatMode): void {
  state.mode = mode;
  notify();
}

export function setSimMode(on: boolean): void {
  state.simMode = on;
  notify();
}
