# LLM-Collab

以 LLM 为中心路由的科研协作系统。消息经过 LLM 理解意图、确定接收者、生成摘要后再分发，所有交流自动沉淀为可检索的知识库。

## 快速开始

### 方式 A：Web 前端（推荐，前后端分离）

```bash
# 1. 设置环境变量
export DEEPSEEK_API_KEY="sk-your-deepseek-key"
export QWEN_API_KEY="sk-your-qwen-key"

# 2. 安装 Python 依赖
pip install -r llm_collab/requirements.txt
pip install fastapi uvicorn

# 3. 启动后端 API 服务器
cd llm_collab
python -m uvicorn server.main:app --reload --port 8000

# 4. 启动前端开发服务器（新终端）
cd llm_collab/web
npm install
npm run dev
# 打开 http://localhost:5173
```

### 方式 B：CLI 命令行

```bash
# 1. 设置环境变量（同上）
# 2. 安装依赖
pip install -r llm_collab/requirements.txt

# 3. 启动
python llm_collab/main.py

# 或跳过交互直接进入
python llm_collab/main.py -p my_research -u 导师 -m llm
```

### 方式 C：Tkinter GUI（桌面原生）

```bash
python -m llm_collab.gui -p my_project -u 导师 -m llm
# 或交互式：
python -m llm_collab.gui
```

三种方式共享同一套数据库（`projects/` 目录），可随意切换。首次启动会引导创建项目。

## 项目结构

```
llm_collab/
├── main.py                 # CLI 入口：项目 → 用户 → 模式
├── cli/                    # 命令行交流模块
│   ├── group_chat.py       #   模式1：项目群聊
│   └── private_chat.py     #   模式2：1对1私聊
├── llm_chat.py             # 模式3：LLM 助手
├── simulator.py            # 虚拟实验室入口（薄包装）
├── simulator/              # 虚拟实验室包
│   ├── main.py             #   入口 & 模式分发
│   ├── characters.py       #   角色定义（老组员A/B、新组员C）
│   ├── display.py          #   显示工具
│   ├── simulation.py       #   LLM 模拟核心
│   ├── agent_executor.py   #   Agent 执行器（OpenCode SDK）
│   ├── group_sim.py        #   群聊模拟
│   └── private_sim.py      #   私聊模拟
├── server/                 # FastAPI 后端 — 为 Web 前端提供 REST API
│   ├── main.py             #   应用入口、CORS、路由挂载
│   └── routes/
│       ├── projects.py     #   项目管理
│       ├── users.py        #   用户管理
│       ├── conversations.py #   会话与消息
│       ├── llm.py          #   LLM 对话、路由、RAG、同步
│       ├── simulator.py    #   群聊/私聊模拟、Agent 执行
│       └── knowledge.py    #   知识库、配置、图谱
├── web/                    # TypeScript Web 前端（前后端分离）
│   ├── index.html
│   ├── package.json        #   Vite + TypeScript
│   ├── vite.config.ts      #   API 代理 → :8000
│   └── src/
│       ├── main.ts         #   入口 & 路由
│       ├── api.ts          #   50 个带类型的 API 调用
│       ├── state.ts        #   响应式状态管理
│       ├── types.ts        #   TypeScript 接口定义
│       ├── screens/        #   页面：项目选择、用户选择、模式选择、主聊天
│       ├── components/     #   组件：会话面板、聊天视图、输入栏、联系人对话框
│       └── styles/         #   "Dark Laboratory" 设计系统
├── gui/                    # Tkinter GUI 界面（保留，功能完整）
│   ├── app.py              #   主窗口 & 启动流程
│   ├── chat_view.py        #   聊天气泡
│   ├── conversation_panel.py # 左侧会话列表
│   ├── input_bar.py        #   底部输入栏
│   └── worker.py           #   后台线程
├── database.py             # SQLite 数据层
├── llm_client.py           # LLM API 封装
├── router.py               # 消息路由
├── rag_engine.py           # RAG 检索（向量 + 图谱双模式）
├── graph_rag.py            # GraphRAG 轻量知识图谱
├── config.json             # API 配置
└── projects/               # 项目数据库（相互隔离）
    ├── projects.json
    ├── project_a.db
    └── project_b.db
```

## 启动流程

```
Web / CLI / GUI
  → 选择/新建项目
    → 选择用户身份
      → 选择交流模式（群聊/私聊/LLM助手）+ 可选模拟器
```

**CLI 参数（仅 CLI + GUI 模式支持）：**

| 参数 | 说明 |
|------|------|
| `-p <name>`, `--project` | 指定项目（跳过项目选择） |
| `-u <name>`, `--user` | 指定用户（跳过身份选择） |
| `-m <mode>`, `--mode` | 指定模式：`group`(1), `private`(2), `llm`(3) |

## 配置

编辑 `llm_collab/config.json`，LLM 和 Embedding 分别配置，API Key 通过环境变量注入：

```json
{
    "llm": {
        "api_key": "${DEEPSEEK_API_KEY}",
        "base_url": "https://api.deepseek.com/v1",
        "model": "DeepSeek-V4-Flash"
    },
    "embedding": {
        "api_key": "${QWEN_API_KEY}",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "model": "text-embedding-v4"
    }
}
```

支持任意 OpenAI 兼容接口，切换 provider 只需修改 `base_url` 和 `model`。

## Web 前端设计

前端采用 **"Dark Laboratory"** 设计语言：深色背景配合多层深度、琥珀与青绿点缀、DM Serif Display / JetBrains Mono / Noto Sans SC 字体组合，CSS 全部通过自定义属性驱动。亮暗双色聊天气泡、逐步展示的交错入场动画，以及网络图谱节点的背景纹理，共同营造出科研协作的氛围。

完整的 17 个斜杠命令、两阶段 Agent 并行执行、联系人推荐气泡一键跳转私聊——所有交互逻辑与原始 Tkinter 版本完全一致，零遗漏。

## API 文档

后端启动后访问 `http://localhost:8000/docs` 查看 Swagger UI。

主要端点：

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/projects` | 列出所有项目 |
| POST | `/api/projects/select` | 选择/初始化项目 |
| GET | `/api/users` | 列出项目成员 |
| GET | `/api/conversations` | 列出用户的会话 |
| POST | `/api/conversations/{id}/messages` | 发送消息 |
| POST | `/api/llm/chat` | LLM 对话 |
| POST | `/api/llm/ask` | RAG 知识库查询 |
| POST | `/api/llm/route` | 消息路由分析 |
| POST | `/api/sync/{id}` | 同步对话至知识库 |
| POST | `/api/sim/group` | 群聊 LLM 模拟 |
| POST | `/api/sim/private` | 私聊 LLM 模拟 |
| POST | `/api/sim/agent-execute` | Agent 执行任务 |
| GET | `/api/graph` | 知识图谱统计 |
| POST | `/api/graph/build` | 构建知识图谱 |

完整 API 文档见 Swagger UI（38 个端点）。

### OpenCode Agent 配置

Simulator 中的虚拟组员通过 OpenCode SDK 获得真正的编程/实验执行能力。需要在 `config.json` 中配置：

```json
{
    "opencode": {
        "base_url": "http://127.0.0.1:4096",
        "api_key": "open"
    }
}
```

OpenCode 服务需在后台运行。每个模拟角色拥有独立的工作空间（`projects/<project>/workspaces/<角色名>/`）和独立的 Agent Session。

## 三种交流模式

### 模式 1：项目群聊 (`group_chat.py`)

项目全员自动参与，每个项目只有一个群聊。消息所有人可见。

| 命令 | 权限 | 说明 |
|------|------|------|
| 直接输入 | 全员 | 发送群消息 |
| `/sync` | 管理员 | 同步群聊至知识库 |
| `/history` | 全员 | 查看历史消息 |
| `/members` | 全员 | 查看群成员 |
| `/ask <问题>` | 全员 | 查询知识库 |
| `/exit` | 全员 | 返回模式选择 |

管理员默认为项目第一个用户（导师），可在项目数据库的 `project_config` 表中修改。支持配置自动 sync：每 N 条消息自动触发一次（设置 `auto_sync_count`）。

### 模式 2：私聊 (`private_chat.py`)

一对一私密对话。进入后选择聊天对象，私聊记录仅双方可见。

| 命令 | 权限 | 说明 |
|------|------|------|
| 直接输入 | 双方 | 发送私聊消息 |
| `/sync` | 任意一方 | 同步对话至知识库 |
| `/history` | 双方 | 查看历史消息 |
| `/ask <问题>` | 双方 | 查询知识库 |
| `/exit` | 双方 | 返回模式选择 |

### 模式 3：LLM 助手 (`llm_chat.py`)

与项目专属 AI 对话。每个用户在每个项目中拥有独立的 LLM 对话线程。

| 命令 | 说明 |
|------|------|
| `/send <消息>` | 经 LLM 分析意图，路由发送给相关成员 |
| `/ask <问题>` | RAG 查询知识库，无结果时自动建议联系人 |
| `/commit <内容>` | 提交知识到知识库 |
| `/inbox` | 查看待处理的路由消息 |
| `/kb` | 查看知识库条目 |
| `/users` | 查看项目成员 |
| `/history` | 当前 LLM 对话历史 |
| `/help` | 显示帮助 |
| `/exit` | 返回模式选择 |
| 直接输入 | 与 LLM 自由对话 |

## 核心概念

```
发送者 ──→ LLM 路由器 ──→ 分析意图、确定接收者、生成摘要
                │
                ├──→ 消息分发至各接收者 inbox
                │
                └──→ 知识提取 → embedding → 知识库
                                          │
提问者 ──→ embedding 检索 ──→ LLM 生成答案 ←──┘
```

- **路由消息**：消息不直接发人，而是经由 LLM 判断该通知谁、说什么，发送者手动确认后发出
- **知识沉淀**：交流中的关键信息自动提取入库（`/commit`），对话可手动同步（`/sync`）
- **RAG 问答**：提问时先检索知识库，由 LLM 综合回答；若信息不足，建议应联系谁并创建对话通道

## GraphRAG 知识图谱

系统支持两种 RAG 模式，通过 `/rag_mode` 切换：

| 模式 | 切换命令 | 联系人推荐依据 |
|------|----------|----------------|
| **向量模式** | `/rag_mode vector` | LLM 根据角色描述猜测 |
| **图谱模式** (默认)| `/rag_mode graph` | 知识图谱实体→提交者证据链 |

### 图谱模式原理

```
知识提交 → LLM提取实体 → 实体→提交者映射
                            ↓
用户提问 → LLM提取问题实体 → 图中精确匹配 + 邻居扩展 + 社区匹配
                            ↓
                      排序返回联系人（附带证据）
```

每条推荐附带**证据**（如"老组员A提交过关于ResNet50的知识：实验A使用ResNet50..."），而非仅靠角色猜测。

### 图谱命令（GUI 中输入）

| 命令 | 说明 |
|------|------|
| `/rag_mode` | 查看当前 RAG 模式 |
| `/rag_mode graph` | 切换到图谱模式 |
| `/rag_mode vector` | 切换回向量模式 |
| `/build_graph` | 对现有知识库全量构建图索引 + 社区检测 |
| `/graph` | 查看图谱统计（实体数、关系边数、社区数） |

### 图谱模式工作流

```bash
# 1. 在 GUI 中启动 LLM 助手模式
python -m llm_collab.gui -p my_project -u 导师 -m llm

# 2. 成员们提交知识
/commit 实验A使用ResNet50，ImageNet准确率92.3%
/commit 实验B使用ViT模型，CIFAR-100准确率85%
/commit 数据处理使用PyTorch DataLoader，batch_size=64

# 3. 切换到图谱模式 + 构建图索引
/rag_mode graph
/build_graph

# 4. 查看图谱状态
/graph
# → 输出: 实体 12 | 关系边 8 | 社区 3

# 5. 基于证据的联系人推荐
/ask 谁了解ResNet50的实验？
# → 推荐"导师"（附证据："实验A使用ResNet50，ImageNet准确率92.3%"）
```

### 技术实现

- **实体提取**：LLM 从每条知识中提取科学实体（模型、数据集、方法、指标等）
- **共现图**：同一知识条目中的实体两两连边，权重为共现次数
- **社区检测**：标签传播算法（纯 Python，零依赖）将实体聚类为"专业知识领域"
- **联系人评分**：精确实体命中 +3 分，社区核心贡献者 +2 分，图邻居扩展 +1 分

## 典型场景

**场景一：导师在 LLM 助手中发送路由消息**

```
[导师 → LLM]> /send 请问实验A的进展如何？

[SEND] 导师: 请问实验A的进展如何？
Analyzing via LLM router...

Intent: ask_question
Routes (2):
  → 老组员A: 导师询问实验A进展，请汇报当前状态
  → 老组员B: 导师询问实验A进展，如有结果请同步

Confirm sending? (y/n): y
[OK] 2 routes confirmed and sent.
```

**场景二：组员在 LLM 助手中提交知识**

```
[老组员A → LLM]> /commit 实验A数据采集完成，测试集准确率92.3%，比baseline高4个百分点

[OK] Knowledge committed (ID: 5)
```

**场景三：查询知识库**

```
[导师 → LLM]> /ask 实验A准确率？

Answer (confidence: high):
实验A在测试集上准确率为92.3%，比baseline高4个百分点。
Based on 1 knowledge entries.
```

**场景四：知识不足时自动牵线**

```
[导师 → LLM]> /ask 实验B的进度如何？

No relevant knowledge found in the database.
Analyzing who might have this information...

老组员B可能负责实验B的推进，建议直接询问。
Suggested contacts:
  - 老组员B: 负责实验B的日常工作

[OK] Auto-created conversation #3
```

**场景五：群聊中同步至知识库**

```
[导师]> 大家好，实验A的结果出来了
[老组员A]> 准确率92.3%，比baseline高4个点
[新组员C]> 厉害！能分享一下详细数据吗？

[导师]> /sync
  正在同步...
  [OK] 已同步 (Knowledge ID: 6)
  摘要: 实验A测试准确率92.3%，团队确认结果并计划分享详细数据...
```

**场景六：模拟组员通过 Agent 执行编程任务**

```
[导师]> 帮我写一个 PyTorch 训练 MNIST 的脚本并运行

[老组员A]> 我来写这个训练脚本，稍等。

  [老组员A 正在执行任务: 编写PyTorch训练MNIST的脚本并运行...]

[老组员A]> 导师，脚本写好了并成功运行。使用了两层卷积网络，
  batch_size=64，训练5个epoch后测试准确率达到98.7%。
  代码和训练日志已保存在工作目录中。
    [已自动存入知识库: PyTorch MNIST训练脚本，两层卷积网络，5 epoch准确率98.7%...]
```

## 虚拟实验室 (`simulator/`)

独立于主系统的 LLM 角色扮演模拟环境。你固定扮演**导师**，其余三人（老组员A/B、新组员C）由 LLM 角色扮演。支持三种交流模式。

**所有三种启动方式均支持模拟器模式**：在模式选择界面勾选"模拟器模式"即可（Web 端为复选框，CLI/GUI 通过 `/sim` 或菜单切换）。

```bash
# CLI
python -m llm_collab.simulator.main                     # 交互选择项目和模式
python -m llm_collab.simulator.main -p my_project -m group  # 直接进入群聊模拟

# GUI
python -m llm_collab.gui -p my_project -u 导师 -m llm

# Web — 在模式选择界面勾选"模拟器模式"
```

### Agent 能力

虚拟组员具备通过 OpenCode Agent 实际执行编程/实验任务的能力。当导师要求执行编程、实验、数据分析、文件操作或联网搜索时，LLM 扮演的角色会自动设置 `agent_task`，由后台 Agent 实际执行，完成后角色以自己身份汇报结果。

**工作流程**:
```
导师发言 → 角色回复过渡语（"我来跑这个实验"）
         → Agent 后台执行任务（OpenCode SDK）
         → 角色以自己身份汇报真实结果
```

**工作空间隔离**:
```
projects/<project>/workspaces/
├── 老组员A/    ← 独立文件空间 + 独立 Agent Session
├── 老组员B/
└── 新组员C/
```

每个角色拥有独立的 workspace 和 Agent 上下文；群聊历史通过 prompt 共享。

### 三种模拟模式

| 模式 | 参数 | 说明 |
|------|------|------|
| 项目群聊 | `-m group` | LLM 扮演全体组员，根据对话历史判断谁会自然接话 |
| 私聊 | `-m private` | 选择一名组员，LLM 扮演该角色进行 1 对 1 对话 |
| LLM 助手 | `-m llm` | 与项目专属 AI 对话（同主系统模式 3） |

**群聊/私聊内可用命令：**

| 命令 | 说明 |
|------|------|
| 直接输入 | 发言 |
| `/ask <问题>` | 查询知识库 |
| `/sync` | 同步对话至知识库 |
| `/history` | 查看本次对话历史 |
| `/exit` | 退出 |

## 项目隔离与权限

- 每个项目拥有独立的 SQLite 数据库（`projects/<name>.db`）
- 项目管理通过 `projects/projects.json` 注册表
- 每个项目有独立的管理员（默认导师），可在项目数据库的 `project_config` 表中修改
- 群聊 `/sync` 仅管理员可用；私聊双方均可 `/sync`
- 支持配置群聊自动 sync（项目数据库 `project_config.auto_sync_count` 字段），0 表示禁用

## 扩展用户

```python
import database as db
db.set_project("my_research")
db.add_user("新成员", "Role description")
```

新增用户会自动加入项目群聊和路由系统。
