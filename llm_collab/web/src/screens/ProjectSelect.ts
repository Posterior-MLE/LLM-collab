import { setScreen, setProject } from "../main";
import { state } from "../state";
import { listProjects, createProject, selectProject } from "../api";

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
      await selectProject(name);
      setProject({ name, created_at: "", description: "" });
      setScreen("user");
    } catch (e) {
      alert("选择项目失败: " + String(e));
    }
  }

  async function onCreate() {
    const name = nameInput.value.trim();
    if (!name) return;
    try {
      const result = await createProject(name);
      if ("error" in result) {
        // Project exists, select it
        await selectProject(name);
        setProject({ name, created_at: "", description: "" });
        setScreen("user");
        return;
      }
      setProject({ name, created_at: "", description: "" });
      setScreen("user");
    } catch (e) {
      alert("创建失败: " + String(e));
    }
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
