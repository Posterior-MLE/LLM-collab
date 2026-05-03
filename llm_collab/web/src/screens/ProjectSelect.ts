import { setScreen, setProject } from "../main";
import { state } from "../state";
import { listProjects, selectProject, getProjectConfig, getOrCreateGroup } from "../api";

export function renderProjectSelect(): HTMLElement {
  const el = document.createElement("div");
  el.className = "screen-center";
  el.innerHTML = `
    <div class="screen-card fade-in">
      <h1>LLM-Collab</h1>
      <p class="subtitle">Research Collaboration System</p>
      <div class="project-list" id="project-list"></div>
      <div class="divider"></div>
      <div class="new-project-row">
        <input class="input-field" id="new-project-name" placeholder="新项目名称..." />
        <button class="btn btn-primary" id="btn-create">创建</button>
      </div>
    </div>
  `;

  const listContainer = el.querySelector("#project-list")!;
  const nameInput = el.querySelector("#new-project-name") as HTMLInputElement;

  async function loadProjects() {
    listContainer.innerHTML = "";
    try {
      const { projects } = await listProjects();
      if (!projects.length) {
        listContainer.innerHTML = `<p class="empty-state">暂无项目，请在下方创建</p>`;
        return;
      }
      projects.forEach((p, i) => {
        const btn = document.createElement("button");
        btn.className = `btn slide-up stagger-${Math.min(i + 1, 5)}`;
        const descHtml = p.description ? `<span class="desc">${escapeHtml(p.description)}</span>` : "";
        btn.innerHTML = `${escapeHtml(p.name)}${descHtml}`;
        btn.addEventListener("click", () => onSelect(p.name));
        listContainer.appendChild(btn);
      });
    } catch (e) {
      listContainer.innerHTML = `<p class="empty-state">加载失败: ${escapeHtml(String(e))}</p>`;
    }
  }

  async function onSelect(name: string) {
    try {
      // Select + get project config + group conversation
      await selectProject(name);
      const config = await getProjectConfig(name);
      if ("error" in config) {
        alert("加载项目配置失败: " + config.error);
        return;
      }
      const group = await getOrCreateGroup(name);
      if ("error" in group) {
        alert("获取群聊失败: " + group.error);
        return;
      }
      state.project = { name, created_at: "", description: "" };
      state.simMode = config.sim_enabled;
      state.adminUserId = config.admin_user_id;
      state.adminUserName = config.admin_user_name;
      state.currentConvId = group.conversation_id;
      setScreen("chat");
    } catch (e) {
      alert("加载项目失败: " + String(e));
    }
  }

  async function onCreate() {
    const name = nameInput.value.trim();
    if (!name) return;
    setProject({ name, created_at: "", description: "" });
    setScreen("setup");
  }

  el.querySelector("#btn-create")!.addEventListener("click", onCreate);
  nameInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter") onCreate();
  });

  loadProjects();
  return el;
}

export function escapeHtml(s: string): string {
  const d = document.createElement("div");
  d.textContent = s;
  return d.innerHTML;
}
