export class InputBar {
  private el: HTMLElement;
  private textarea: HTMLTextAreaElement;
  private sendBtn: HTMLButtonElement;
  private onSend: (content: string) => void;
  private onCommand: (text: string) => void;

  constructor(
    onSend: (content: string) => void,
    onCommand: (text: string) => void,
  ) {
    this.onSend = onSend;
    this.onCommand = onCommand;

    this.el = document.createElement("div");
    this.el.className = "input-bar";

    this.textarea = document.createElement("textarea");
    this.textarea.placeholder = "输入消息... (Enter 发送, Shift+Enter 换行)";
    this.textarea.rows = 1;

    this.sendBtn = document.createElement("button");
    this.sendBtn.className = "btn-send";
    this.sendBtn.textContent = "发送";

    this.el.appendChild(this.textarea);
    this.el.appendChild(this.sendBtn);

    // Events
    this.textarea.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        this.doSend();
      }
    });

    this.sendBtn.addEventListener("click", () => this.doSend());

    // Auto-resize
    this.textarea.addEventListener("input", () => {
      this.textarea.style.height = "auto";
      this.textarea.style.height = Math.min(this.textarea.scrollHeight, 120) + "px";
    });
  }

  getElement(): HTMLElement {
    return this.el;
  }

  private doSend(): void {
    const content = this.textarea.value.trim();
    if (!content) return;
    this.textarea.value = "";
    this.textarea.style.height = "auto";

    if (content.startsWith("/")) {
      this.onCommand(content);
    } else {
      this.onSend(content);
    }
  }

  disable(): void {
    this.textarea.disabled = true;
    this.sendBtn.disabled = true;
  }

  enable(): void {
    this.textarea.disabled = false;
    this.sendBtn.disabled = false;
  }

  focus(): void {
    this.textarea.focus();
  }
}
