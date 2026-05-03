import "./styles/main.css";
import { state, subscribe, setScreen, setProject } from "./state";
import { renderProjectSelect } from "./screens/ProjectSelect";
import { renderSetupWizard } from "./screens/SetupWizard";
import { renderChatScreen } from "./screens/ChatScreen";
import { initTheme, createThemeToggle } from "./components/ThemeToggle";

initTheme();

const app = document.getElementById("app")!;

document.body.appendChild(createThemeToggle());

export function render(): void {
  app.innerHTML = "";
  switch (state.screen) {
    case "project":
      app.appendChild(renderProjectSelect());
      break;
    case "setup":
      app.appendChild(renderSetupWizard());
      break;
    case "chat":
      app.appendChild(renderChatScreen());
      break;
  }
}

subscribe(render);
render();

export { setScreen, setProject };
