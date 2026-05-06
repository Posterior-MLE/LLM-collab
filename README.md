# LLM-Collab

以 LLM 为中心路由的智能协作系统。消息经过 LLM 理解意图、确定接收者、生成摘要后再分发，所有交流自动沉淀为可检索的知识库。

## 快速开始

```bash
# 1. 设置环境变量
export DEEPSEEK_API_KEY="sk-your-deepseek-key"
export QWEN_API_KEY="sk-your-qwen-key"

# 2. 安装 Python 依赖
pip install -r llm_collab/requirements.txt
pip install fastapi uvicorn

# 3. 安装前端依赖
cd llm_collab/web
npm install

# 4. 一键启动（回到项目根目录）
cd ../..
python start_web.py
# 自动启动后端 :8000 + 前端 :5173，打开浏览器
```

也可以分开启动：

```bash
# 终端 1：后端
cd llm_collab
python -m uvicorn server.main:app --host 127.0.0.1 --port 8000

# 终端 2：前端
cd llm_collab/web
npm run dev
# 打开 http://localhost:5173
```

首次启动会引导创建项目，或通过 Web 界面左侧面板创建。

## 项目结构

```
llm_collab/
├── server/                     # FastAPI 后端 — REST API
│   ├── main.py                 #   应用入口、CORS、路由挂载
│   └── routes/
│       ├── projects.py         #   项目管理
│       ├── users.py            #   用户管理
│       ├── conversations.py    #   会话与消息
│       ├── llm.py              #   LLM 对话、路由、RAG、同步
│       ├── simulator.py        #   群聊/私聊模拟、Agent 执行
│       └── knowledge.py        #   知识库、配置、图谱
├── web/                        # TypeScript Web 前端
│   ├── index.html
│   ├── package.json            #   Vite + TypeScript
│   ├── vite.config.ts          #   API 代理 → :8000
│   └── src/
│       ├── main.ts             #   入口 & 路由
│       ├── api.ts              #   类型安全 API 调用
│       ├── state.ts            #   响应式状态管理
│       ├── types.ts            #   TypeScript 接口定义
│       ├── screens/            #   页面：项目选择、项目设置向导、主聊天
│       ├── components/         #   聊天视图、会话面板、输入栏、联系人对话框
│       └── styles/             #   "Dark Laboratory" 设计系统
├── simulator/                  # 模拟器（Web 共用）
│   ├── simulation.py           #   LLM 模拟核心
│   ├── agent_executor.py       #   Agent 执行器（OpenCode SDK）
│   └── characters.py           #   角色定义
├── database.py                 # SQLite 数据层
├── llm_client.py               # LLM API 封装
├── router.py                   # 消息路由
├── rag_engine.py               # RAG 检索（向量 + 图谱双模式）
├── graph_rag.py                # GraphRAG 轻量知识图谱
├── config.json                 # API 配置
└── projects/                   # 项目数据库（相互隔离）
    ├── projects.json
    └── <project>.db
```

> **已弃用**：CLI 命令行（`cli/`）、Tkinter GUI（`gui/`）、模拟器 CLI 入口等已移至 `deprecated/` 目录，不再维护。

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

### OpenCode Agent 配置

Simulator 中的虚拟组员通过 OpenCode SDK 获得真正的编程/实验执行能力：

```json
{
    "opencode": {
        "base_url": "http://127.0.0.1:4096",
        "api_key": "open"
    }
}
```

OpenCode 服务需在后台运行。每个模拟角色拥有独立的工作空间（`projects/<project>/workspaces/<角色名>/`）和独立的 Agent Session。

## Web 前端设计

前端采用 **"Dark Laboratory"** 设计语言：深色背景配合多层深度、琥珀与青绿点缀、DM Serif Display / JetBrains Mono / Noto Sans SC 字体组合，CSS 全部通过自定义属性驱动。亮暗双色聊天气泡、逐步展示的交错入场动画。

核心特性：
- **模拟器模式**：LLM 扮演可自定义的虚拟角色进行群聊/私聊，Agent 异步执行编程任务并实时展示执行链路，支持随时终止 Agent
- **智能联系人推荐**：基于知识图谱证据的智能推荐，一键跳转私聊，自动排除提问者本人
- **18 个斜杠命令**：RAG 问答、知识提交、消息路由、图谱管理、对话同步等
- **批量知识同步**：`/sync` 批量判断消息价值，大幅提升同步速度
- **Agent 并行执行**：多个角色同时执行各自任务，前端实时轮询展示 live log，支持强制终止
- **灵活角色配置**：支持自定义角色名称、职责、人设，不限于科研场景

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
| GET | `/api/sim/agent-status/{name}` | Agent 实时状态 |
| GET | `/api/graph` | 知识图谱统计 |
| POST | `/api/graph/build` | 构建知识图谱 |

完整 API 文档见 Swagger UI（38 个端点）。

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
- **知识沉淀**：交流中的关键信息自动提取入库，对话可手动同步（`/sync`）
- **RAG 问答**：提问时先检索知识库，由 LLM 综合回答；若信息不足，建议应联系谁并创建对话通道

## 交流模式

进入项目后默认处于**群聊**，可通过左侧会话面板按钮切换。

### 群聊

项目全员参与，每个项目只有一个群聊。所有消息对全员可见。在模拟器模式下，自定义角色由 LLM 扮演自动回复。支持全部斜杠命令。

### 私聊

一对一私密对话。点击左侧会话面板的"+私聊"按钮或联系人推荐气泡即可进入。私聊记录仅双方可见。在模拟器模式下，私聊对象由 LLM 扮演。

### LLM 助手

与项目专属 AI 对话。每个用户在每个项目中拥有独立的 LLM 对话线程。

## GraphRAG 知识图谱

系统支持两种 RAG 模式，在 Web 界面中通过 `/rag_mode` 切换：

| 模式 | 命令 | 联系人推荐依据 |
|------|------|----------------|
| **向量模式** | `/rag_mode vector` | LLM 根据角色分析（自动排除提问者） |
| **图谱模式** (默认) | `/rag_mode graph` | LLM 综合分析知识库全貌（知识条目、实体关系、社区结构）后生成推荐（自动排除提问者） |

### 图谱模式原理

参照 Microsoft GraphRAG Local Search 的四阶段流水线：

```
        用户提问
           ↓
Stage 1 ─ 向量检索 → 提取 seed entities（问题关联的知识实体）
           ↓
Stage 2 ─ 从 seed entities 向外扩散：
          ├─ Text Units: 包含这些实体的知识条目
          ├─ Neighbors: 图中 1-hop 邻居实体 → 其知识条目
          ├─ Relations: 实体共现边（权重）
          └─ Communities: 实体所属的专业知识社区 + 核心贡献者
           ↓
Stage 3 ─ 按实体匹配数/权重排序 → 截断至 token 预算
           ↓
Stage 4 ─ 结构化 entity-centric prompt → LLM 综合推理
           ↓
      生成联系人推荐（附带具体证据）
```

相比旧版"全量数据一次性灌入 LLM"，Local Search 以问题关联的实体为入口，向外扩散收集上下文，显著减少无关噪音，让 LLM 聚焦于最有信息量的数据。每条推荐附带来自实际知识条目的**证据片段**。旧有的硬编码三层评分作为 LLM 调用失败时的自动 fallback。

### 图谱命令

| 命令 | 说明 |
|------|------|
| `/rag_mode` | 查看当前 RAG 模式 |
| `/rag_mode graph` | 切换到图谱模式 |
| `/rag_mode vector` | 切换回向量模式 |
| `/build_graph` | 对现有知识库全量构建图索引 + 社区检测 |
| `/graph` | 查看图谱统计（实体数、关系边数、社区数） |

### 技术实现

- **实体提取**：LLM 从每条知识中提取科学实体（模型、数据集、方法、指标等）
- **共现图**：同一知识条目中的实体两两连边，权重为共现次数
- **社区检测**：标签传播算法（纯 Python，零依赖）将实体聚类为"专业知识领域"
- **联系人推荐**（主）：Local Search 四阶段流水线——向量检索定位 seed entities → 从 seeds 扩散构建候选上下文（text units + neighbors + relations + communities）→ 按实体匹配数/权重排序过滤 → entity-centric structured prompt → LLM 生成推荐
- **联系人推荐**（fallback）：精确实体命中 +3 分，社区核心贡献者 +2 分，图邻居扩展 +1 分（LLM 失败时自动降级）

## 虚拟实验室 (Simulator)

LLM 角色扮演模拟环境。你固定扮演**项目管理员**，其他成员由 LLM 根据可自定义的角色配置进行扮演。

### 角色配置

角色名称、职责、人设均可在项目创建时自定义（默认提供三个预设模板：老组员A/B、新组员C）。系统提示词使用管理员的实际名称而非硬编码"导师"，适用于科研、开发、设计等各种协作场景。

### Agent 能力

虚拟角色具备通过 OpenCode Agent 实际执行编程任务的能力。当管理员要求执行编程、数据分析、文件操作或联网搜索时，LLM 扮演的角色会自动设置 `agent_task`，由后台 Agent 实际执行，完成后角色以自己身份向管理员汇报结果。

**工作流程**:
```
管理员发言 → 角色回复过渡语（"我来处理这个"）
           → Agent 后台执行任务（OpenCode SDK）
           → 角色以自己身份汇报真实结果
           → 前端实时展示 Agent 执行链路（思考、工具调用、输出）
           → 可随时点击 ⏹ 停止 按钮强制终止
```

**工作空间隔离**:
```
projects/<project>/workspaces/
├── 角色A/    ← 独立文件空间 + 独立 Agent Session
├── 角色B/
└── 角色C/
```

每个角色拥有独立的 workspace 和 Agent 上下文；群聊历史通过 prompt 共享。

## 项目隔离与权限

- 每个项目拥有独立的 SQLite 数据库（`projects/<name>.db`）
- 项目管理通过 `projects/projects.json` 注册表
- 每个项目有独立的管理员，可在项目数据库的 `project_config` 表中修改
- 群聊同步（`/sync`）仅管理员可用；私聊双方均可同步
- 支持配置群聊自动 sync（`auto_sync_count` 字段），0 表示禁用
