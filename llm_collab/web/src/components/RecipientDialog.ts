import { state } from "../state";
import { listUsers } from "../api";
import type { User } from "../types";
import { escapeHtml } from "../screens/ProjectSelect";

export function showRecipientDialog(currentUserId: number): Promise<User | null> {
  return new Promise(async (resolve) => {
    const project = state.project!.name;
    let users: User[] = [];
    try {
      const result = await listUsers(project);
      users = result.users.filter(u => u.id !== currentUserId);
    } catch (e) {
      resolve(null);
      return;
    }

    if (!users.length) {
      alert("没有其他用户可私聊。");
      resolve(null);
      return;
    }

    const overlay = document.createElement("div");
    overlay.className = "dialog-overlay";

    let userListHtml = "";
    for (const u of users) {
      userListHtml += `<div class="user-list-item" data-id="${u.id}">${escapeHtml(u.name)} (${escapeHtml(u.role)})</div>`;
    }

    overlay.innerHTML = `
      <div class="dialog">
        <h3>选择私聊对象</h3>
        <div id="recipient-list">${userListHtml}</div>
        <div class="dialog-actions">
          <button class="btn-small" id="dlg-cancel">取消</button>
        </div>
      </div>
    `;

    document.body.appendChild(overlay);

    // Click outside to close
    overlay.addEventListener("click", (e) => {
      if (e.target === overlay) {
        overlay.remove();
        resolve(null);
      }
    });

    overlay.querySelector("#dlg-cancel")!.addEventListener("click", () => {
      overlay.remove();
      resolve(null);
    });

    const items = overlay.querySelectorAll(".user-list-item");
    for (const item of items) {
      item.addEventListener("click", () => {
        const uid = parseInt((item as HTMLElement).dataset.id || "0");
        const user = users.find(u => u.id === uid);
        overlay.remove();
        resolve(user || null);
      });
    }
  });
}
