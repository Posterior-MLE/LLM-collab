import type { Project, AppScreen } from "./types";

export interface AppState {
  screen: AppScreen;
  project: Project | null;
  simMode: boolean;
  currentConvId: number | null;
  adminUserId: number | null;
  adminUserName: string | null;
  agentPending: number;
}

export const state: AppState = {
  screen: "project",
  project: null,
  simMode: false,
  currentConvId: null,
  adminUserId: null,
  adminUserName: null,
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
