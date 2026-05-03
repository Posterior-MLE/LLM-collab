#!/usr/bin/env python3
"""One-click launcher: starts FastAPI backend + Vite frontend, opens browser."""

import subprocess
import sys
import time
import webbrowser
import os

ROOT = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR = os.path.join(ROOT, "llm_collab")
FRONTEND_DIR = os.path.join(BACKEND_DIR, "web")


def main():
    print("=" * 44)
    print("  LLM-Collab — 启动 Web 界面")
    print("=" * 44)
    print()

    # ── Backend ──
    print("[1/2] 启动 FastAPI 后端...")

    # Kill any leftover process on port 8000
    if sys.platform == "win32":
        import subprocess as _sp
        try:
            result = _sp.run(
                ["netstat", "-ano"], capture_output=True, text=True,
            )
            for line in result.stdout.splitlines():
                if ":8000" in line and "LISTENING" in line:
                    pid = line.strip().split()[-1]
                    _sp.run(["taskkill", "/PID", pid, "/F"], capture_output=True)
                    print(f"      已终止旧进程 (PID {pid})")
        except Exception:
            pass

    # Clear stale bytecode
    import shutil
    for root, dirs, _ in os.walk(BACKEND_DIR):
        for d in dirs:
            if d == "__pycache__":
                shutil.rmtree(os.path.join(root, d), ignore_errors=True)

    backend = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "server.main:app",
         "--host", "127.0.0.1", "--port", "8000", "--reload",
         "--reload-dir", BACKEND_DIR],
        cwd=BACKEND_DIR,
    )

    # Wait for backend to be ready
    print("      等待后端就绪...", end="", flush=True)
    for _ in range(10):
        time.sleep(0.5)
        print(".", end="", flush=True)
        try:
            import urllib.request
            urllib.request.urlopen("http://127.0.0.1:8000/api/health", timeout=1)
            print(" OK")
            break
        except Exception:
            pass
    else:
        print(" 超时! 请检查后端是否正常启动。")

    # ── Frontend ──
    print("[2/2] 启动 Vite 前端...")
    npm_cmd = "npm.cmd" if sys.platform == "win32" else "npm"
    frontend = subprocess.Popen(
        [npm_cmd, "run", "dev"],
        cwd=FRONTEND_DIR,
    )

    time.sleep(2)

    # ── Browser ──
    url = "http://localhost:5173"
    print(f"\n  打开浏览器: {url}")
    webbrowser.open(url)

    print()
    print(f"  后端:  http://127.0.0.1:8000")
    print(f"  文档:  http://127.0.0.1:8000/docs")
    print(f"  前端:  {url}")
    print()
    print("  按 Ctrl+C 停止所有服务。")
    print("=" * 44)

    try:
        backend.wait()
    except KeyboardInterrupt:
        print("\n正在停止...")
        backend.terminate()
        frontend.terminate()
        backend.wait()
        frontend.wait()
        print("已停止。")


if __name__ == "__main__":
    main()
