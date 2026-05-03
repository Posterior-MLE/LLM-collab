import "./styles/main.css";
import { state, subscribe, setScreen, setProject, setUser, setSimMode } from "./state";
import { renderProjectSelect } from "./screens/ProjectSelect";
import { renderUserSelect } from "./screens/UserSelect";
import { renderModeSelect } from "./screens/ModeSelect";
import { renderChatScreen } from "./screens/ChatScreen";
import { initTheme, createThemeToggle } from "./components/ThemeToggle";

// Apply saved theme before first paint
initTheme();

const app = document.getElementById("app")!;

// Fixed theme toggle — lives outside the app container
document.body.appendChild(createThemeToggle());

export function render(): void {
  app.innerHTML = "";
  switch (state.screen) {
    case "project":
      app.appendChild(renderProjectSelect());
      break;
    case "user":
      app.appendChild(renderUserSelect());
      break;
    case "mode":
      app.appendChild(renderModeSelect());
      break;
    case "chat":
      app.appendChild(renderChatScreen());
      break;
  }
}

subscribe(render);
render();

export { setScreen, setProject, setUser, setSimMode };
