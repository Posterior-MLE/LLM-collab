import { setScreen, setUser } from "../main";
import { state } from "../state";
import { listUsers } from "../api";
import { escapeHtml } from "./ProjectSelect";

export function renderUserSelect(): HTMLElement {
  const el = document.createElement("div");
  el.className = "screen-center";
  const projectName = state.project?.name || "";
  el.innerHTML = `
    <div class="screen-card fade-in">
      <p class="subtitle" style="margin-bottom:0;">项目: ${escapeHtml(projectName)}</p>
      <h1 style="margin-top:0;">选择身份</h1>
      <div class="user-list" id="user-list"></div>
      <button class="btn-back" id="btn-back">← 返回项目选择</button>
    </div>
  `;

  const listContainer = el.querySelector("#user-list")!;

  async function load() {
    try {
      const { users } = await listUsers(projectName);
      users.forEach((u, i) => {
        const btn = document.createElement("button");
        btn.className = `btn slide-up stagger-${Math.min(i + 1, 5)}`;
        const adminTag = u.is_admin ? ' <span class="admin-tag">[管理员]</span>' : "";
        btn.innerHTML = `${escapeHtml(u.name)} <span class="role-tag">— ${escapeHtml(u.role)}</span>${adminTag}`;
        btn.addEventListener("click", () => {
          setUser(u);
          setScreen("mode");
        });
        listContainer.appendChild(btn);
      });
    } catch (e) {
      listContainer.innerHTML = `<p class="empty-state">加载失败: ${escapeHtml(String(e))}</p>`;
    }
  }

  el.querySelector("#btn-back")!.addEventListener("click", () => setScreen("project"));
  load();
  return el;
}
