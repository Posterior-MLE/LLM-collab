import { setScreen } from "../main";
import { state } from "../state";
import type { CharacterConfig } from "../types";
import { setupProject } from "../api";
import { escapeHtml } from "./ProjectSelect";

const PRESETS: CharacterConfig[] = [
  {
    name: "老组员A",
    role: "Senior Member A",
    persona: "你是老组员A，一位资深研究员。你经验丰富、做事主动、注重细节。你通常第一个给出具体信息或进展汇报。你乐于指导新组员，对导师布置的任务响应积极。你的语言风格：专业但不生硬，常带具体数据或实例，回复长度适中。",
    enabled: true,
  },
  {
    name: "老组员B",
    role: "Senior Member B",
    persona: "你是老组员B，一位资深研究员。你善于分析，偶尔会提出质疑或反问以推动深入思考。你对实验设计和方法论很敏感，常提出有价值的补充意见或替代方案。你的语言风格：理性、有条理，喜欢分点说明，有时会先问清楚再表态。",
    enabled: true,
  },
  {
    name: "新组员C",
    role: "Junior Member C",
    persona: "你是新组员C，刚加入课题组不久。你热情好学，但经验尚浅，有时需要确认细节。你积极承担具体执行工作，遇到不懂的会主动请教。你的语言风格：语气轻松、偶尔使用表情或语气词，回复相对简短，尊敬前辈。",
    enabled: true,
  },
];

export function renderSetupWizard(): HTMLElement {
  const el = document.createElement("div");
  el.className = "screen-center setup-wizard";

  const presetRows = PRESETS.map((p, i) => buildCharRow(p, i)).join("");
  const presetNames = PRESETS.map(p => p.name);

  el.innerHTML = `
    <div class="screen-card fade-in setup-card">
      <h1>创建项目</h1>
      <p class="subtitle">配置项目基本信息与模拟器角色</p>

      <div class="setup-body">
        <div class="setup-left">
          <div class="setup-admin-row">
            <label>项目名称</label>
            <input class="input-field" id="setup-project-name" value="${escapeHtml(state.project?.name || '')}" placeholder="输入项目名称..." />
          </div>

          <div class="setup-admin-row">
            <label>管理员名称</label>
            <input class="input-field" id="setup-admin-name" value="导师" placeholder="管理员名称..." />
          </div>

          <div class="setup-sim-toggle">
            <label class="checkbox-row">
              <input type="checkbox" id="setup-sim-toggle" />
              启用模拟器模式 (LLM 扮演虚拟组员)
            </label>
          </div>
        </div>

        <div class="setup-right">
          <div class="char-panel" id="char-panel" style="display:none">
            <h3>角色配置</h3>
            <div id="char-list" class="char-grid">
              ${presetRows}
            </div>
            <button class="btn-add-char" id="btn-add-char">+ 添加自定义角色</button>
          </div>
        </div>
      </div>

      <div class="btn-row">
        <button class="btn btn-primary" id="btn-create-project">创建项目</button>
        <button class="btn" id="btn-back">← 返回项目选择</button>
      </div>
    </div>
  `;

  const simToggle = el.querySelector("#setup-sim-toggle") as HTMLInputElement;
  const charPanel = el.querySelector("#char-panel") as HTMLElement;
  const charList = el.querySelector("#char-list") as HTMLElement;
  const PRESETS_BY_NAME = new Map(PRESETS.map(p => [p.name, p]));

  simToggle.addEventListener("change", () => {
    charPanel.style.display = simToggle.checked ? "block" : "none";
  });

  // Toggle individual character
  charList.addEventListener("change", (e) => {
    const target = e.target as HTMLElement;
    if (target.classList.contains("char-toggle")) {
      const row = target.closest(".char-row") as HTMLElement;
      row.classList.toggle("disabled", !(target as HTMLInputElement).checked);
    }
  });

  // Edit / delete character
  charList.addEventListener("click", (e) => {
    const target = e.target as HTMLElement;
    if (target.classList.contains("btn-edit-char")) {
      const row = target.closest(".char-row") as HTMLElement;
      toggleEdit(row, PRESETS_BY_NAME);
    }
    if (target.classList.contains("btn-delete-char")) {
      const row = target.closest(".char-row") as HTMLElement;
      if (PRESETS_BY_NAME.has(row.dataset.name || "")) {
        const cb = row.querySelector(".char-toggle") as HTMLInputElement;
        cb.checked = false;
        row.classList.add("disabled");
      } else {
        row.remove();
      }
    }
  });

  // Add custom character
  el.querySelector("#btn-add-char")!.addEventListener("click", () => {
    const row = buildCharRow({ name: "", role: "", persona: "", enabled: true }, -1);
    const div = document.createElement("div");
    div.innerHTML = row;
    const el2 = div.firstElementChild as HTMLElement;
    charList.appendChild(el2);
    toggleEdit(el2, PRESETS_BY_NAME);
  });

  // Back button
  el.querySelector("#btn-back")!.addEventListener("click", () => {
    setScreen("project");
  });

  // Create project
  el.querySelector("#btn-create-project")!.addEventListener("click", async () => {
    const projectName = (el.querySelector("#setup-project-name") as HTMLInputElement).value.trim();
    const adminName = (el.querySelector("#setup-admin-name") as HTMLInputElement).value.trim();
    const simEnabled = simToggle.checked;

    if (!projectName) { alert("请输入项目名称"); return; }
    if (!adminName) { alert("请输入管理员名称"); return; }

    const characters: CharacterConfig[] = [];
    if (simEnabled) {
      const rows = charList.querySelectorAll<HTMLElement>(".char-row");
      rows.forEach(row => {
        const enabled = (row.querySelector(".char-toggle") as HTMLInputElement).checked;
        // If editing, read from inputs; otherwise read stored data
        const nameInput = row.querySelector(".edit-name") as HTMLInputElement | null;
        const roleInput = row.querySelector(".edit-role") as HTMLInputElement | null;
        const personaInput = row.querySelector(".edit-persona") as HTMLTextAreaElement | null;

        const name = nameInput ? nameInput.value.trim() : (row.querySelector(".char-name")?.textContent || "");
        const role = roleInput ? roleInput.value.trim() : (row.querySelector(".char-role")?.textContent || "");
        const persona = personaInput ? personaInput.value.trim() : (row.dataset.personaFull || "");

        if (name) {
          characters.push({ name, role, persona, enabled });
        }
      });
    }

    try {
      const result = await setupProject({
        name: projectName,
        admin_name: adminName,
        sim_enabled: simEnabled,
        characters,
      });
      if ("error" in result) {
        alert("创建失败: " + result.error);
        return;
      }
      state.project = { name: projectName, created_at: "", description: "" };
      state.adminUserId = result.admin_user_id;
      state.adminUserName = result.admin_user_name;
      state.simMode = simEnabled;
      state.currentConvId = result.conversation_id;
      setScreen("chat");
    } catch (e) {
      alert("创建失败: " + String(e));
    }
  });

  return el;
}

function buildCharRow(c: CharacterConfig, index: number): string {
  const checked = c.enabled ? "checked" : "";
  const disabledClass = c.enabled ? "" : "disabled";
  const isPreset = index >= 0;
  const personaEscaped = escapeHtml(c.persona);
  return `
    <div class="char-row ${disabledClass}" data-name="${escapeHtml(c.name)}" data-preset="${isPreset}" data-persona-full="${personaEscaped}">
      <div class="char-row-top">
        <input type="checkbox" class="char-toggle" ${checked} />
        <div class="char-info">
          <span class="char-name">${escapeHtml(c.name) || "新角色"}</span>
          <span class="char-role">${escapeHtml(c.role) || "角色描述"}</span>
          <div class="char-persona-preview">${escapeHtml(c.persona.slice(0, 60))}${c.persona.length > 60 ? "…" : ""}</div>
        </div>
        <div class="char-actions">
          <button class="btn-small btn-edit-char">编辑</button>
          <button class="btn-small btn-delete-char">删除</button>
        </div>
      </div>
    </div>
  `;
}

function toggleEdit(row: HTMLElement, presets: Map<string, CharacterConfig>) {
  const isEditing = row.classList.contains("editing");
  if (isEditing) {
    const nameInput = row.querySelector(".edit-name") as HTMLInputElement;
    const roleInput = row.querySelector(".edit-role") as HTMLInputElement;
    const personaInput = row.querySelector(".edit-persona") as HTMLTextAreaElement;

    const name = nameInput.value.trim() || "新角色";
    const role = roleInput.value.trim() || "角色描述";
    const persona = personaInput.value.trim();

    row.querySelector(".char-name")!.textContent = name;
    row.querySelector(".char-role")!.textContent = role;
    const preview = row.querySelector(".char-persona-preview")!;
    preview.textContent = persona.slice(0, 60) + (persona.length > 60 ? "…" : "");
    row.dataset.name = name;
    row.dataset.personaFull = persona;

    const form = row.querySelector(".char-edit-form");
    if (form) form.remove();
    row.classList.remove("editing");
    (row.querySelector(".btn-edit-char") as HTMLElement).textContent = "编辑";
  } else {
    // Enter edit mode
    const name = row.querySelector(".char-name")!.textContent || "";
    const role = row.querySelector(".char-role")!.textContent || "";
    // Get full persona: prefer data attribute, fall back to preset
    let personaFull = row.dataset.personaFull || "";
    if (!personaFull && row.dataset.name) {
      const preset = presets.get(row.dataset.name);
      if (preset) personaFull = preset.persona;
    }

    const form = document.createElement("div");
    form.className = "char-edit-form";
    form.innerHTML = `
      <label>名称</label>
      <input class="input-field edit-name" value="${escapeHtml(name)}" />
      <label>角色</label>
      <input class="input-field edit-role" value="${escapeHtml(role)}" />
      <label>人设提示词</label>
      <textarea class="input-field edit-persona" rows="4">${escapeHtml(personaFull)}</textarea>
    `;
    row.appendChild(form);
    row.classList.add("editing");
    (row.querySelector(".btn-edit-char") as HTMLElement).textContent = "保存";
  }
}
