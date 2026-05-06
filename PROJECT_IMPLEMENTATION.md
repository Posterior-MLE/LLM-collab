# LLM-Collab 项目实现文档

## 目录

1. [项目总览](#1-项目总览)
2. [架构模式](#2-架构模式)
3. [模块详解](#3-模块详解)
   - [3.1 配置层](#31-配置层)
   - [3.2 数据层 — database.py](#32-数据层--databasepy)
   - [3.3 LLM 客户端 — llm_client.py](#33-llm-客户端--llm_clientpy)
   - [3.4 消息路由 — router.py](#34-消息路由--routerpy)
   - [3.5 向量 RAG — rag_engine.py](#35-向量-rag--rag_enginepy)
   - [3.6 图谱 RAG — graph_rag.py](#36-图谱-rag--graph_ragpy)
   - [3.7 模拟器](#37-模拟器)
   - [3.8 FastAPI 服务端](#38-fastapi-服务端)
   - [3.9 Web 前端](#39-web-前端)
4. [函数依赖关系](#4-函数依赖关系)
5. [数据结构与数据流](#5-数据结构与数据流)
6. [API 设计](#6-api-设计)

---

## 1. 项目总览

LLM-Collab 是一个**以 LLM 为中心路由的智能协作系统**。人类用户作为项目管理员，与 LLM 扮演的虚拟团队成员进行群聊、私聊交流。系统自动将对话中的知识提取入库（向量嵌入 + 知识图谱），支持 RAG 问答和基于证据的联系人推荐。虚拟成员具备通过 OpenCode Agent 实际执行编程任务的能力。

**技术栈**：

| 层 | 技术 |
|---|---|
| 后端框架 | Python FastAPI + Uvicorn |
| 数据存储 | SQLite（每项目独立数据库） |
| LLM 接口 | OpenAI 兼容 SDK（DeepSeek + Qwen） |
| 前端框架 | TypeScript + Vite（无框架，原生 DOM） |
| Agent SDK | OpenCode SDK（ai4pa_opencode_sdk） |
| 向量嵌入 | text-embedding-v4（Qwen） |
| 图谱算法 | 标签传播（纯 Python，零依赖） |

---

## 2. 架构模式

### 2.1 分层架构

```
┌─────────────────────────────────────────────┐
│  表示层 (Presentation)                       │
│  Web 前端: main.ts → Screens → Components    │
│  REST API: FastAPI 路由层                     │
├─────────────────────────────────────────────┤
│  业务逻辑层 (Business Logic)                  │
│  router.py    — 消息路由                      │
│  rag_engine.py — 知识检索与同步               │
│  graph_rag.py — 知识图谱与联系人推荐           │
│  simulator/  — LLM 角色扮演模拟               │
├─────────────────────────────────────────────┤
│  基础设施层 (Infrastructure)                  │
│  llm_client.py — LLM API 封装                │
│  database.py   — SQLite 数据访问              │
│  agent_executor.py — Agent 执行引擎           │
├─────────────────────────────────────────────┤
│  持久层 (Persistence)                        │
│  projects/*.db     — 项目数据库               │
│  projects/projects.json — 项目注册表          │
└─────────────────────────────────────────────┘
```

### 2.2 核心设计模式

**a. 项目隔离 (Database-per-Project)**

每个项目拥有独立的 SQLite 数据库文件 `projects/<name>.db`。通过全局变量 `_active_project` 切换上下文，所有数据库操作自动作用于当前项目。`projects.json` 作为项目注册表。这保证了多项目间的完全数据隔离，无需复杂的行级权限。

**b. 单例模式 (Singleton)**

- `llm_client.py` 中的 LLM/Embedding 客户端：首次调用时初始化，后续复用
- `agent_executor.py` 中的 `get_executor()`：全局唯一 AgentExecutor 实例

**c. 观察者模式 (Observer)**

前端 `state.ts` 实现简易发布-订阅：`state` 对象变更时通知所有订阅者（通过 `render()` 重绘界面）。

**d. 策略模式 (Strategy)**

RAG 引擎支持两种检索策略——向量检索和图谱检索，通过 `project_config.rag_mode` 在运行时切换。`answer_question()` 作为统一入口，内部根据模式分发。

**e. 代理模式 (Proxy)**

前端 `api.ts` 封装所有 HTTP 请求，统一处理 `x-project` 头注入、错误处理和 JSON 解析。前端组件不直接接触 `fetch`。

---

## 3. 模块详解

### 3.1 配置层

#### `config.json` — 运行时配置

| 配置节 | 用途 |
|---|---|
| `llm` | 对话模型：DeepSeek-V4-Flash，API key 从 `DEEPSEEK_API_KEY` 环境变量注入 |
| `embedding` | 嵌入模型：text-embedding-v4，API key 从 `QWEN_API_KEY` 环境变量注入 |
| `opencode` | Agent 执行服务：本地 OpenCode SDK，默认 `127.0.0.1:4096` |

配置值支持 `${ENV_VAR}` 语法，通过 `_resolve_env()` 递归解析。

---

### 3.2 数据层 — `database.py`

**职责**：所有 SQLite 数据访问的单一入口。约 1100 行，涵盖 13 张表的 CRUD。

#### 数据库模式（13 张表）

```
users                    — 用户 (id, name, role)
conversations            — 会话 (id, topic, chat_type, created_by)
conversation_participants— 会话-用户多对多
conversation_messages    — 会话消息 (id, conversation_id, sender_id, content, synced)
messages                 — 遗留路由消息 (id, sender_id, content, msg_type)
message_routes           — 消息路由记录 (id, message_id, recipient_id, summarized_content, status)
knowledge_entries        — 知识条目 (id, content, source_type, submitter_id, embedding BLOB)
knowledge_entities       — 知识实体 (id, knowledge_id, entity_name, entity_type, submitter_id)
entity_relations         — 实体共现关系 (id, entity_a, entity_b, co_occurrence_count)
expertise_communities    — 专业知识社区 (id, label, entity_names JSON, key_contributors JSON)
typed_entity_relations   — 类型化实体关系 (id, entity_a, entity_b, relation_type, weight, evidence, source_type)
person_entity_map        — 人物实体映射 (id, entity_name UNIQUE, user_id, role, is_character)
project_config           — 项目配置键值存储 (key, value)
```

#### 核心函数

**项目管理**

```
create_project(name, description) → bool
    └─ 创建 .db 文件 → init_db() → 注册到 projects.json

setup_project(name, description, admin_name, sim_enabled, characters) → (admin_id, admin_name) | None
    └─ create_project() → add_user(admin) → seed character users
    → init_project_config(admin_id, sim_enabled, characters_json)

set_project(name)
    └─ 设置全局 _active_project，切换数据库上下文

init_db()
    └─ 创建全部 11 张表（CREATE TABLE IF NOT EXISTS）
```

**用户管理**

```
get_users() → [(id, name, role), ...]
get_user_by_name(name) → (id, name, role) | None
add_user(name, role) → id | None
get_admin() → (id, name) | None
    └─ 读取 project_config 中 admin_user_id
```

**会话管理**

```
get_or_create_group_chat(project_name) → conversation_id
    └─ 查找现有群聊 → 若无，收集全部用户 → create_conversation()

get_or_create_private_chat(user_a_id, user_b_id) → conversation_id
    └─ 查找两人共同参与的 private 会话 → 若无，创建新会话

get_or_create_llm_chat(user_id) → conversation_id
    └─ 每个用户一个 LLM 对话线程

add_conversation_message(conversation_id, sender_id, content) → message_id
get_conversation_messages(conv_id) → [(id, sender_id, content, created_at, sender_name), ...]
get_conversations_for_user(user_id) → [(id, topic, created_at), ...]
```

**知识管理**

```
add_knowledge(content, submitter_id, source_type, source_message_id, embedding) → knowledge_id
    └─ embedding 以 float32 BLOB 存储

get_all_knowledge_with_embeddings() → [(id, content, embedding, source_type, created_at, submitter_name), ...]
    └─ 解码 BLOB 为 np.float32 数组，供向量检索使用

get_all_knowledge(limit) → [(id, content, source_type, created_at, submitter), ...]
```

**图谱操作**

```
add_knowledge_entity(knowledge_id, entity_name, entity_type, submitter_id)
upsert_entity_relation(entity_a, entity_b)
    └─ entity_a < entity_b 字典序排序 → INSERT OR REPLACE 递增 counter

get_submitters_for_entity(entity_name) → [(submitter_id, name, knowledge_id, content), ...]
get_all_entity_relations() → [(entity_a, entity_b, count), ...]
get_neighbor_entities(entity_name) → [neighbor_name, ...]

add_community(label, entity_names, summary, key_contributors)
    └─ entity_names / key_contributors 以 JSON 数组存储
get_all_communities() → [(label, entity_names, summary, key_contributors), ...]
get_communities_for_entity(entity_name) → [community_label, ...]
```

**类型化实体关系**

```
add_typed_relation(entity_a, entity_b, relation_type, weight, evidence, source_type) → int
    └─ 插入一条类型化关系边，记录 evidence[:300] 作为上下文

get_typed_relations(entity_name, relation_type=None) → list[tuple]
    ├─ 查询某实体的所有类型化关系，可按 relation_type 过滤
    └─ 返回: [(entity_a, entity_b, relation_type, weight, evidence, source_type), ...]

get_entity_owners(entity_name) → list[dict]
    └─ 查找对某实体有 responsible_for 关系的人物
```

**人物实体映射**

```
get_person_entities() → list[str]
    └─ 从 knowledge_entities 中提取所有 type='person' 的实体名

upsert_person_entity_map(entity_name, user_id, role, is_character)
    └─ ON CONFLICT(entity_name) upsert，建立人物实体→用户记录映射

get_person_map_by_name(entity_name) → dict | None
    └─ 返回 {entity_name, user_id, role, is_character}

get_all_person_maps() → list[dict]
    └─ 返回所有人物实体映射

get_person_responsibilities(person_name) → list[dict]
    └─ 查询某人 responsible_for/expert_in 的所有实体
```

**配置管理**

```
get_project_config(key, default=None) → str | None
set_project_config(key, value)
init_project_config(admin_user_id, sim_enabled, characters_json)
    └─ 写入 admin_user_id, auto_sync_count(0), rag_mode("graph"),
       sim_enabled, characters_config
```

**同步追踪**

```
get_unsynced_conversation_messages(conv_id) → [(msg_id, content, sender_id, sender_name), ...]
    └─ 查询 synced=0 且不以 [SYS] 开头的消息

mark_conversation_message_synced(msg_id)
```

---

### 3.3 LLM 客户端 — `llm_client.py`

**职责**：封装所有 LLM 和 Embedding 调用，提供统一的内部接口。约 380 行。

#### 内部机制

```
_resolve_env(value) → value
    └─ 递归解析字符串中的 ${ENV_VAR}，支持 dict/list 嵌套

_load_config() → dict
    └─ 读取 config.json → _resolve_env() → 缓存

_get_llm_client() → OpenAI client
_get_emb_client() → OpenAI client
    └─ 懒加载单例，通过 _load_config() 获取配置
```

#### 对话与嵌入

```
chat(system_prompt, user_message, model=None, temperature=0.3) → str
    ├─ 被调用者: router.route_message(), rag_engine._answer_vector(),
    │           rag_engine._sync_vector(), simulator.simulation.*,
    │           graph_rag.extract_entities(), graph_rag._summarize_community()
    └─ 依赖: _get_llm_client()

get_embedding(text) → np.ndarray (float32)
    ├─ 被调用者: rag_engine._store_vector(), rag_engine.retrieve(),
    │           rag_engine._sync_graph(), graph_rag.index_knowledge()
    └─ 依赖: _get_emb_client()
```

#### 智能分析

```
analyze_message(sender_name, content, team_members) → dict
    ├─ 功能: LLM 判断消息意图 (ask_question/share_knowledge/request_action/general_chat)
    │        确定接收者，为每个接收者生成定制摘要，判断是否需要发送者确认
    ├─ 输出: {intent, routes: [{recipient, summary, priority}], knowledge_update, needs_confirmation}
    ├─ 被调用者: router.route_message()
    └─ 依赖: chat()

answer_query(question, user_name, knowledge_entries, team_members) → dict
    ├─ 功能: 基于检索到的知识条目生成答案，推荐联系人
    ├─ 关键: 从 team_members 中过滤掉提问者自身，prompt 中注入
    │        "CRITICAL: NEVER suggest the person who is asking the question"
    ├─ 输出: {answer, confidence, missing_info, suggested_contacts: [{name, reason, evidence, role}]}
    ├─ 被调用者: rag_engine._answer_vector(), graph_rag.graph_answer_question()
    └─ 依赖: chat()

suggest_contacts_for_missing_knowledge(question, user_name, team_members) → dict
    ├─ 功能: 知识库无结果时，基于团队角色推测可能帮助的人
    ├─ 输出: {suggestion, suggested_contacts, recommended_action}
    ├─ 被调用者: rag_engine._answer_vector(), graph_rag.graph_answer_question(),
    │           server/routes/llm.py (suggest-contacts 端点)
    └─ 依赖: chat()

summarize_conversation(messages) → str
    ├─ 功能: 从对话中提取事实性知识（中文摘要）
    ├─ 被调用者: rag_engine._sync_vector()
    └─ 依赖: chat()

judge_knowledge_value(sender_name, content, context, project_name) → bool
    ├─ 功能: 单条消息知识价值判断
    ├─ 被调用者: 旧版 _sync_graph（已替换为批量版本）
    └─ 依赖: chat()

batch_judge_knowledge_value(messages, project_name, batch_size=15) → [(sender_name, content, is_knowledge), ...]
    ├─ 功能: 批量判断多条消息的知识价值，每 15 条一组一次 LLM 调用
    ├─ 被调用者: rag_engine._sync_graph()
    └─ 依赖: chat()
```

---

### 3.4 消息路由 — `router.py`

**职责**：遗留的消息路由系统，对用户消息进行 LLM 分析后分发。

```
route_message(sender_name, content) → dict
    ├─ 流程: get_user_by_name(sender) → llm.analyze_message(team_members)
    │        → db.save_message() → db.save_routes(各接收者摘要)
    │        → 若 knowledge_update 非空 → llm.get_embedding()
    │        → db.add_knowledge()
    ├─ 输出: {message_id, intent, summary_differs, routes, knowledge_update}
    └─ 依赖: database.*, llm_client.analyze_message(), llm_client.get_embedding()

confirm_routes(sender_name, route_ids) → int
    ├─ 流程: 验证每条路由属于该发送者且状态为 pending → 确认
    └─ 依赖: database.get_user_by_name(), database.confirm_route()
```

---

### 3.5 向量 RAG — `rag_engine.py`

**职责**：知识存储、向量检索、RAG 问答、对话同步。~200 行。

#### 内部函数

```
cosine_similarity(a, b) → float
    └─ 标准余弦相似度

_use_graph() → bool
    └─ 读取 project_config 中 rag_mode，判断是否为 "graph"

_store_vector(content, submitter_name, source_type, source_message_id) → dict
    ├─ 流程: llm.get_embedding(content) → db.add_knowledge(embedding)
    └─ 被调用者: store_knowledge(), _sync_graph()

_answer_vector(question, user_name) → dict
    ├─ 流程: retrieve(question, top_k=10) → 若有结果:
    │        llm.answer_query(question, user_name, entries, team_members)
    │        若无结果: llm.suggest_contacts_for_missing_knowledge(question, user_name, team_members)
    └─ 被调用者: answer_question()
```

#### 公共 API

```
store_knowledge(content, submitter_name, source_type, source_message_id) → dict
    ├─ 流程: _store_vector() → 若 _use_graph() → graph_rag.index_knowledge()
    └─ 依赖: _store_vector(), graph_rag.index_knowledge()

retrieve(query_text, top_k=5, threshold=0.3) → [entry, ...]
    ├─ 流程: llm.get_embedding(query) → 遍历所有知识条目的嵌入向量
    │        → cosine_similarity → 过滤 ≥ threshold → 排序取 top_k
    └─ 被调用者: _answer_vector(), graph_rag.graph_answer_question(),
                server/routes/llm.py (/llm/ask 端点)

answer_question(question, user_name) → dict
    ├─ 策略分发: 若 _use_graph() → graph_rag.graph_answer_question()
    │           否则 → _answer_vector()
    └─ 被调用者: server/routes/llm.py (/llm/ask 端点)

sync_conversation_to_knowledge(conversation_id, requester_name) → dict
    ├─ 流程: 若 _use_graph() → _sync_graph()
    │        否则 → _sync_vector()
    └─ 依赖: _sync_graph() 或 _sync_vector()
```

#### 同步机制

```
_sync_vector(conv, user) → dict
    ├─ 流程: 收集所有消息 → llm.summarize_conversation()
    │        → llm.get_embedding(summary) → db.add_knowledge()
    ├─ 特点: 整场对话压缩为一个摘要，一条知识存入
    └─ 依赖: llm.summarize_conversation(), llm.get_embedding()

_sync_graph(conversation_id, user) → dict
    ├─ 流程: db.get_unsynced_conversation_messages()
    │        → llm.batch_judge_knowledge_value(每 15 条一批)
    │        → 对 YES 的消息: llm.get_embedding(原始文本)
    │        → db.add_knowledge() → graph_rag.index_knowledge()
    │        → db.mark_conversation_message_synced()
    ├─ 特点: 批量判断大幅提升速度 (~3x for 50 messages)
    └─ 依赖: database.*, llm.batch_judge_knowledge_value(), llm.get_embedding(),
             graph_rag.index_knowledge()
```

---

### 3.6 图谱 RAG — `graph_rag.py`

**职责**：轻量知识图谱，提供基于证据的联系人推荐。~920 行。主推荐引擎为 Local Search 风格 LLM 驱动（四阶段：实体提取→候选上下文构建→排序过滤→LLM 生成），硬编码四层评分为 fallback。所有图谱数据存储在 SQLite 中。

#### 实体提取

```
extract_entities(content) → [{name, type}, ...]
    ├─ 功能: LLM 从知识内容中提取科学/技术实体
    │         (类型: model, dataset, method, metric, experiment, tool, concept, person)
    ├─ 依赖: llm.chat()
    └─ 被调用者: index_knowledge()

extract_entities_and_relations(content) → {entities: [{name, type}], relations: [{from, to, type}]}
    ├─ 功能: LLM 一次调用同时提取实体 + 类型化关系
    │         实体类型新增 task；关系类型: responsible_for, expert_in, contributes_to,
    │         uses, produces, member_of
    ├─ 校验: relations 的 from/to 必须在 entities 列表中
    └─ 容错: LLM 失败时 fallback 到 extract_entities() (entity-only)
```

#### 图谱构建

```
index_knowledge(knowledge_id, content, submitter_name) → [entity_name, ...]
    ├─ 流程: extract_entities_and_relations(content)
    │        → 每个实体 → db.add_knowledge_entity(knowledge_id, entity, type, submitter)
    │        → 所有实体对 → db.upsert_entity_relation(entity_a, entity_b)
    │        → 类型化关系 → db.add_typed_relation(from, to, type, evidence)
    └─ 被调用者: rag_engine.store_knowledge(), rag_engine._sync_graph(),
                build_full_graph()

build_full_graph(progress_callback=None) → int
    ├─ 流程: 遍历所有知识条目 → 对每条调用 index_knowledge()
    └─ 被调用者: server/routes/knowledge.py (/graph/build 端点)
```

#### 社区检测

```
_build_adjacency() → {entity: [(neighbor, weight), ...]}
    └─ 来源: db.get_all_entity_relations()

_label_propagation(adj, iterations=5) → {entity: label_id}
    ├─ 算法: 标签传播
    │   1. 初始化: 每个实体以自身为标签
    │   2. 迭代: 每个实体采纳邻居中权重最高的标签
    │   3. 收敛后返回标签分配

_group_by_label(labels) → {label: [entity_names]}
_summarize_community(entity_list_str, key_contributors) → (label_name, summary)
    └─ 依赖: llm.chat() — LLM 为社区命名和写摘要

build_expertise_communities(progress_callback=None) → int
    ├─ 流程: _build_adjacency() → _label_propagation()
    │        → 过滤小簇 (≥2 实体) → 找关键贡献者
    │        → _summarize_community() → db.add_community()
    └─ 被调用者: server/routes/knowledge.py (/graph/build 端点)
```

#### 人物—实体映射

```
build_person_graph() → int
    ├─ 功能: 从角色配置 + 用户表构建人物实体映射，填入 person_entity_map 表
    ├─ 流程:
    │   1. 读 project_config 中 characters_config JSON
    │   2. 对每个角色 → db.upsert_person_entity_map(name, user_id, role, is_character=1)
    │   3. 剩余未映射用户 → is_character=0
    │   4. 扫描 knowledge_entities 中 type='person' 的实体 → 匹配 users 表
    └─ 被调用者: server/routes/knowledge.py (/graph/build 端点)
```

#### 联系人推荐（主引擎 — Local Search 风格 LLM 驱动）

```
recommend_contacts_llm(question, user_name, knowledge_entries=None) → [{name, user_id, role, score, reason, evidence}, ...]
    ├─ 模式: 参照 Microsoft GraphRAG Local Search 的四阶段流水线
    │
    │   Stage 1 — 实体提取 (Entity Extraction)
    │     ├─ 向量检索问题 → 获取相关知识条目
    │     ├─ 从知识条目中提取关联实体 → seed_entity_set
    │     └─ 依赖: rag_engine.retrieve(), db.get_entities_for_knowledge()
    │
    │   Stage 2 — 构建候选上下文 (Build Candidate Context)
    │     ├─ 对每个 seed entity 向外扩散:
    │     │   ├─ Text Units: db.get_knowledge_by_entity(ename)
    │     │   ├─ Neighbors: db.get_neighbor_entities(ename) → 1-hop 图扩展
    │     │   ├─ Relations: (entity, neighbor, co-occurrence weight)
    │     │   ├─ Communities: db.get_communities_for_entity(ename)
    │     │   └─ Typed Relations: db.get_typed_relations(ename)
    │     │       → 筛选 person 实体的 expert_in/responsible_for/contributes_to 边
    │     │       → 聚合为 candidate_experts {person: {entities, relations}}
    │     └─ 去重 + 标记每个条目匹配的实体数量
    │
    │   Stage 3 — 排序与过滤 (Rank & Filter)
    │     ├─ Text Units: 按匹配实体数排序 → top 15
    │     ├─ Relations: 按共现权重排序 → top 12
    │     ├─ Communities: 按匹配种子实体数排序 → top 8
    │     └─ Token 预算控制 (~8000 tokens)
    │
    │   Stage 4 — 生成回答 (Generate Response)
    │     ├─ 构建结构化 prompt:
    │     │   [Seed Entities] → [Team Members] → [Text Units] → [Relations]
    │     │   → [Communities] → [Typed Expertise Relations]
    │     ├─ LLM 综合推理 → 生成推荐 (理由 + 证据)
    │     └─ 解析 JSON → db.get_user_by_name() 补充 user_id/role
    │
    ├─ 容错: LLM 调用失败 → 自动 fallback 到 recommend_contacts() (硬编码评分)
    │         无 seed entities → 返回 []
    ├─ 依赖: rag_engine.retrieve(), db.get_entities_for_knowledge(),
    │        db.get_knowledge_by_entity(), db.get_neighbor_entities(),
    │        db.get_communities_for_entity(), llm.chat()
    └─ 被调用者: graph_answer_question()
```

#### 联系人推荐（fallback — 硬编码三层评分）

```
recommend_contacts(question, top_k=5, exclude_name=None) → [{name, user_id, role, score, reason, evidence}, ...]
    ├─ 算法: 四层评分机制
    │   Tier 1: 精确实体命中 → +3 分 + 证据文本
    │   Tier 2: 图中邻居扩展 → +1 分
    │   Tier 3: 社区关键贡献者 → +2 分
    │   Tier 4: 类型化关系匹配
    │     expert_in → +4 分, responsible_for → +3 分, contributes_to → +2 分
    ├─ 关键: exclude_name 参数确保不推荐提问者本人
    └─ 被调用者: recommend_contacts_llm() (作为 fallback)

graph_answer_question(question, user_name) → dict
    ├─ 流程: rag_engine.retrieve() 尝试向量检索
    │   ├─ 有结果: llm.answer_query() + recommend_contacts_llm()
    │   │          → _merge_contacts(llm_contacts, graph_contacts)
    │   ├─ 无结果: recommend_contacts_llm()
    │   │          → 若无结果 → llm.suggest_contacts_for_missing_knowledge()
    │   └─ 统一转换为 {answer, confidence, suggested_contacts, found}
    └─ 被调用者: rag_engine.answer_question()

_merge_contacts(llm_contacts, graph_contacts) → [Contact, ...]
    ├─ 功能: 图谱联系人优先，LLM 联系人补充（标记"基于角色推测"）
    └─ 内部使用
```

---

### 3.7 模拟器

#### `simulator/__init__.py` — 路径初始化

```
自动将 llm_collab/ 加入 sys.path
```

#### `simulator/characters.py` — 角色定义

```
CHARACTERS: dict = {
    "老组员A": {role: "资深成员", persona: "..."},
    "老组员B": {role: "资深成员", persona: "..."},
    "新组员C": {role: "新成员", persona: "..."},
}

build_personas_block(characters) → str
    └─ 将角色配置列表格式化为 LLM prompt 块

get_characters_from_config() → [{name, role, persona}, ...] | None
    ├─ 流程: 读 project_config 中 sim_enabled 和 characters_config
    │        → 若 sim_enabled=1，返回角色列表；否则返回 None
    └─ 被调用者: server/routes/simulator.py (/sim/group, /sim/private)
```

#### `simulator/simulation.py` — LLM 角色扮演

```
_format_history(history, max_recent=20) → str
    └─ 将对话历史格式化为 "[name]: message" 行

simulate_responses(history, advisor_message, characters, admin_name="管理员") → [{name, message, knowledge, agent_task}, ...]
    ├─ 功能: LLM 同时扮演所有角色，根据上下文决定是否回复
    │        system prompt 中告知角色项目背景和管理员名称
    ├─ 输出: 每个角色可回复: message (对话文本), knowledge (可提取的知识),
    │        agent_task (需要执行的任务)
    ├─ 被调用者: server/routes/simulator.py (/sim/group)
    └─ 依赖: llm.chat(), build_personas_block()

simulate_single_response(character_name, persona, history, user_message, admin_name) → {name, message, knowledge, agent_task}
    ├─ 功能: 一对一私聊模拟，一个角色回复
    ├─ 被调用者: server/routes/simulator.py (/sim/private)
    └─ 依赖: llm.chat()

generate_agent_report(character_name, persona, task, result, context, admin_name) → {name, message, knowledge}
    ├─ 功能: Agent 执行完成后，以角色口吻生成汇报消息
    ├─ 被调用者: server/routes/simulator.py (/sim/agent-report),
    │           ChatScreen.ts (agent 完成后)
    └─ 依赖: llm.chat()
```

#### `simulator/agent_executor.py` — Agent 执行引擎

```
AgentExecutor 类
    ├─ __init__(base_url, api_key)
    │   └─ 创建 OpencodeSDK 客户端
    │
    ├─ set_workspace(base_dir)
    │   └─ 设置工作空间根目录: projects/<project>/workspaces/
    │
    ├─ _char_dir(character_name) → Path
    │   └─ 每个角色独立目录: workspaces/<character>/
    │
    ├─ _get_or_create_session(character_name) → session_id
    │   ├─ 线程安全 (双重检查锁)
    │   ├─ 尝试从 session.json 恢复已有 session
    │   └─ 新建 session 时持久化 ID 到磁盘
    │
    ├─ execute_task_async(character_name, task, timeout=600, persona, context)
    │   ├─ 功能: 后台线程执行任务，立即返回
    │   ├─ 流程: 设置初始状态 → 启动守护线程 → _execute_sync()
    │   └─ 被调用者: server/routes/simulator.py (/sim/agent-execute)
    │
    ├─ _execute_sync(character_name, task, timeout, persona, context)
    │   ├─ 流程: _get_or_create_session()
    │   │        → 记录消息基线 (用于增量 diff)
    │   │        → 构建 persona block + context block
    │   │        → 发送任务 (要求以 [TASK_COMPLETE] 标记结束)
    │   │        → 截图初始消息 → _wait_for_result()
    │   └─ 依赖: _get_or_create_session(), _wait_for_result()
    │
    ├─ _wait_for_result(character_name, session_id, timeout) → str
    │   ├─ 流程: 循环调用 _poll_cycle()
    │   │        → 停滞检测: 60s 无新消息则查询 session status
    │   │        → 硬超时: 600s 返回超时消息
    │   └─ 依赖: _poll_cycle()
    │
    ├─ _poll_cycle(character_name, session_id, cycle_timeout=10) → str | None
    │   ├─ 双路径检测:
    │   │   Path 1 (内容): 检查回复末尾 300 字符是否含 [TASK_COMPLETE]
    │   │   Path 2 (状态): session 变为 "idle"/"error"/"aborted"
    │   └─ 线程超时: 10s
    │
    ├─ get_task_state(character_name) → dict | None
    │   └─ 返回当前执行状态 ({status, task, session_id, messages[], result, error})
    │
    ├─ _snapshot_session_messages(character_name, session_id) → [AgentMessage, ...]
    │   ├─ 转换 SDK 消息为 UI 友好格式
    │   └─ 支持类型: text, reasoning, tool (status/input/output/error/title),
    │                step-start/finish, agent, subtask, retry, snapshot, patch, compaction
    │
    └─ cleanup() — 清理所有 session

get_executor() → AgentExecutor (全局单例)
cleanup_executor() — 全局清理
```

---

### 3.8 FastAPI 服务端

#### `server/main.py` — 应用入口

```
创建 FastAPI 应用
├─ CORS 中间件: 允许所有来源
├─ x-project 中间件: 每个请求自动 db.set_project(header)
├─ 全局异常处理: 500 → JSON {error}
└─ 挂载 6 个路由模块 (全部前缀 /api)
    ├─ projects.router     → /api/projects/*
    ├─ users.router        → /api/users/*
    ├─ conversations.router→ /api/conversations/*
    ├─ llm.router          → /api/llm/*, /api/sync/*, /api/inbox
    ├─ simulator.router    → /api/sim/*
    └─ knowledge.router    → /api/knowledge/*, /api/config/*, /api/graph/*
```

#### `server/routes/projects.py` — 项目端点

```
GET    /api/projects              → list_projects()
POST   /api/projects              → create_project(name, description)
POST   /api/projects/setup        → setup_project(name, description, admin_name, sim_enabled, characters[])
GET    /api/projects/{name}/config→ get_project_config() → {sim_enabled, admin_user_id, admin_user_name}
POST   /api/projects/select       → set_project(name)
```

**关键端点 `POST /api/projects/setup`**：

```
流程: db.create_project()
    → db.init_db()
    → db.add_user(admin_name, "管理员")
    → db.add_user(共 3 成员: 老组员A/B, 新组员C)
    → db.init_project_config(admin_id, sim_enabled, characters_json)
    → db.get_or_create_group_chat()
    → 返回 {status, project, conversation_id, admin_user_id, admin_user_name}
```

#### `server/routes/users.py` — 用户端点

```
GET /api/users        → db.get_users() + is_admin 标记
GET /api/users/{name} → db.get_user_by_name()
```

#### `server/routes/conversations.py` — 会话端点

```
GET    /api/conversations?user_id=X           → db.get_conversations_for_user()
GET    /api/conversations/{id}                 → db.get_conversation()
GET    /api/conversations/{id}/messages        → db.get_conversation_messages()
POST   /api/conversations/{id}/messages        → db.add_conversation_message()
POST   /api/conversations/group                → db.get_or_create_group_chat()
POST   /api/conversations/private              → db.get_or_create_private_chat()
POST   /api/conversations/llm                  → db.get_or_create_llm_chat()
```

#### `server/routes/llm.py` — LLM 端点

```
POST /api/llm/chat              → {system, message} → llm.chat()
POST /api/llm/route             → {sender_name, content} → router.route_message()
POST /api/llm/route/confirm     → {sender_name, route_ids} → router.confirm_routes()
POST /api/llm/ask               → {question, user_name} → rag_engine.answer_question()
POST /api/llm/suggest-contacts  → {question, user_name} → llm.suggest_contacts_for_missing_knowledge()
POST /api/llm/commit            → {content, user_name} → rag_engine.store_knowledge()
POST /api/sync/{conv_id}        → {user_name} → rag_engine.sync_conversation_to_knowledge()
GET  /api/inbox?user_name=X     → db.get_pending_routes()
```

#### `server/routes/simulator.py` — 模拟器端点

```
POST /api/sim/group             → {history, last_message, admin_name}
    └─ characters.get_characters_from_config()
    → simulation.simulate_responses(characters=chars)

POST /api/sim/private           → {character_name, persona, history, user_message, admin_name}
    └─ simulation.simulate_single_response()

POST /api/sim/agent-report      → {character_name, persona, task, result, context, admin_name}
    └─ simulation.generate_agent_report()

POST /api/sim/agent-execute     → {character_name, task, workspace, persona, context}
    └─ agent_executor.get_executor().execute_task_async()

GET  /api/sim/agent-status/{name} → agent_executor.get_executor().get_task_state()
GET  /api/sim/characters          → characters.get_characters_from_config()
POST /api/sim/set-workspace        → agent_executor.get_executor().set_workspace()
```

#### `server/routes/knowledge.py` — 知识与图谱端点

```
GET  /api/knowledge?limit=20    → db.get_all_knowledge()
GET  /api/config/{key}           → db.get_project_config()
PUT  /api/config/{key}           → db.set_project_config()
GET  /api/config                 → {rag_mode, auto_sync_count}
GET  /api/graph                  → {entities, relations, communities, community_list}
POST /api/graph/build            → graph_rag.build_full_graph()
                                   → graph_rag.build_expertise_communities()
                                   → graph_rag.build_person_graph()
GET  /api/graph/person/{name}    → 人物图谱邻域 (user_info, responsibilities,
                                   typed_relations, neighbors, communities, knowledge)
```

---

### 3.9 Web 前端

#### 入口与路由 — `main.ts`

```
main.ts
├─ initTheme() → 从 localStorage 恢复主题
├─ 创建主题切换按钮 → 挂载到 body
├─ render() 函数 (订阅 state 变化)
│   ├─ state.screen === "project" → renderProjectSelect()
│   ├─ state.screen === "setup"   → renderSetupWizard()
│   └─ state.screen === "chat"    → renderChatScreen()
└─ 首次渲染
```

#### 状态管理 — `state.ts`

```
AppState {
    screen: "project" | "setup" | "chat"
    project: Project | null
    simMode: boolean
    currentConvId: number
    adminUserId: number | null
    adminUserName: string | null
    agentPending: number
}

subscribe(fn) → unsubscribe
notify() → 调用所有订阅者
```

#### API 封装 — `api.ts`

```
通用函数 req<T>(method, path, body?, project?)
    ├─ 自动设置 Content-Type: application/json
    ├─ 注入 x-project 头 (项目上下文)
    ├─ 错误处理: 尝试解析 JSON error → 回退到 HTTP statusText
    └─ 返回: res.json() (泛型 T)

导出 ~25 个类型安全 API 函数，覆盖全部后端端点
```

#### 页面/组件树

```
renderProjectSelect()         ← screen="project"
    ├─ 项目列表 (按钮 + 交错过场动画)
    ├─ 新建项目输入
    └─ 点击已有项目 → selectProject → getProjectConfig → getOrCreateGroup → chat
        新建项目 → setup wizard

renderSetupWizard()           ← screen="setup"
    ├─ 左面板: 项目名, 管理员名, 模拟器开关
    ├─ 右面板: 角色配置网格 (sim 开启时显示)
    │   ├─ 3 个预设角色 (可开关/编辑/删除)
    │   └─ + 添加自定义角色
    └─ 提交 → setupProject() API → 设状态 → chat

renderChatScreen()            ← screen="chat"
    ├─ ConversationPanel (左 sidebar)
    │   ├─ 搜索框
    │   ├─ +Group / +Private / +LLM 按钮
    │   ├─ 会话列表 (群/私/LLM 图标)
    │   └─ Home 按钮 → 返回项目选择
    ├─ ChatView (消息区域)
    │   ├─ 消息气泡 (自/他人/系统/知识)
    │   ├─ 联系人推荐气泡
    │   └─ Agent 执行日志面板
    ├─ 思考指示器 (点动画 + Agent 停止按钮)
    └─ InputBar (自动扩展 textarea)
        ├─ Enter 发送, Shift+Enter 换行
        └─ / 前缀触发斜杠命令
```

#### 核心交互流程 — `ChatScreen.ts`

```
onSend(content)
    ├─ sendMessage(convId, adminUserId, content) → 存入后端
    ├─ addMessage(adminUserName, content, isSelf=true) → 显示在 UI
    ├─ 若 simMode + private chat → triggerPrivateSim()
    ├─ 若 simMode + group chat → triggerGroupSim()
    └─ 若 LLM chat → triggerLLMResponse()

triggerGroupSim()
    ├─ showThinking("虚拟组员")
    ├─ getMessages(convId) → 获取对话历史
    ├─ simGroup(history, lastMessage, project, adminName) → LLM 模拟
    ├─ 对每个 SimResponse:
    │   ├─ 查找角色用户 → sendMessage(convId, userId, msg)
    │   ├─ addMessage(roleName, msg) → 显示气泡
    │   ├─ 若 knowledge → commitKnowledge(msg, name)
    │   └─ 若 agent_task → 加入 agentTasks 列表
    ├─ 若 agentTasks 非空 → runAgentTasksParallel(agentTasks)
    └─ hideThinking()

runAgentTasksParallel(agentTasks)
    ├─ 为每个任务创建 AgentLogHandle → chatView.addAgentLog()
    ├─ simAgentExecute(charName, task, workspace, persona, context)
    ├─ pollAgentStatus(charName) ← 每 2s 轮询 + 10min 超时
    │   ├─ 更新 AgentLogHandle 的 live log
    │   └─ 支持 _abortedAgents 中断
    ├─ 完成后 simAgentReport() → sendMessage → commitKnowledge
    └─ onAgentComplete()

triggerPrivateSim()
    ├─ 识别私聊对象 (从 conversation participants)
    ├─ 合并群聊历史 + 私聊历史 (按时间排序去重)
    ├─ simPrivate(charName, persona, history, uesrMsg, project, adminName)
    └─ 处理 response → sendMessage → commitKnowledge → handle agent_task

斜杠命令:
    /ask <question>     → RAG 问答 → 展示答案 + 知识条目 + 联系人推荐
    /commit <content>   → 直接提交知识
    /sync               → 同步当前对话到知识库
    /rag_mode [graph|vector] → 查看/切换 RAG 模式
    /graph              → 查看知识图谱统计
    /build_graph        → 重建知识图谱
    /inbox              → 查看待处理路由消息
    /kb                 → 列出最近知识条目
    /users              → 列出项目成员
    /history            → 显示消息总数
    /exit               → 返回项目选择
    /help               → 显示所有命令
```

#### 组件细节

**ChatView** — 消息显示 + Markdown/LaTeX 渲染

```
loadMessages(messages, currentUserId, onContactClick, isContactVisited)
    ├─ 渲染每条消息: 区分 [SYS]/[LLM]/[KB]/[CONTACT] 前缀
    ├─ 保留活跃的 AgentLogHandle (避免被 DOM 清除覆盖)
    ├─ 已访问的联系人气泡降低不透明度 (contact-bubble--visited)
    └─ 检查 atBottom (60px 阈值) → 仅用户已在底部时自动滚动

addMessage(senderName, content, isSelf, type) → void
    ├─ 气泡内使用 renderMarkdown(content) 渲染为 HTML
    └─ 支持 Markdown (标题/列表/表格/代码块/引用) + LaTeX 公式 (KaTeX)

addSystemMessage(text) → void
    └─ 同样经过 renderMarkdown() 渲染（通常为纯文本，保持居中）

addAgentLog(characterName, task) → AgentLogHandle
    ├─ 可折叠面板: 状态标识 + 角色名 + 任务预览 + 展开/折叠
    └─ 实时日志: 文本/推理/工具调用(输入/输出/错误)/步骤/子任务

addContactBubble(contact, onClick, visited?)
    └─ 可点击联系人卡片: 姓名 + 角色 + 推荐理由 + 证据
```

**Markdown 渲染引擎** — `markdown.ts`

```
renderMarkdown(text) → HTML string
    ├─ Phase 1: 提取 LaTeX 公式 → KaTeX 渲染 → 占位符替换
    │   ├─ 块公式: $$...$$ 和 \[...\]
    │   └─ 行内公式: $...$ 和 \(...\)
    ├─ Phase 2: marked 解析 Markdown → HTML (gfm + breaks)
    └─ Phase 3: 还原 KaTeX 渲染结果到占位符位置

依赖: marked (Markdown 引擎) + katex (LaTeX 渲染)
```

**ConversationPanel** — 会话面板

```
搜索框 (placeholder 切换)
三个按钮: +Group, +Private, +LLM
会话列表 → 当前活跃高亮
    ├─ [群] 群聊
    ├─ [私] 私聊 (显示对方名称)
    └─ [LLM] AI 助手
Home 按钮 → setScreen("project")
```

**InputBar** — 输入栏

```
自动扩展 textarea (42px min, 120px max)
Enter → 触发 onSend 或 onCommand
Shift+Enter → 换行
/ 前缀 → 命令模式
发送按钮 (琥珀渐变)
enable()/disable()/focus() 外部控制
```

---

## 4. 函数依赖关系

### 4.1 核心调用链

```
用户发送消息
    │
    ├── ChatScreen.onSend()
    │   ├── api.sendMessage() ────────→ POST /api/conversations/{id}/messages
    │   │   └── database.add_conversation_message()
    │   │
    │   └── ChatScreen.triggerGroupSim()
    │       ├── api.simGroup() ───────→ POST /api/sim/group
    │       │   ├── characters.get_characters_from_config()
    │       │   └── simulation.simulate_responses()
    │       │       └── llm.chat()
    │       │
    │       └── ChatScreen.runAgentTasksParallel()
    │           ├── api.simAgentExecute() → POST /api/sim/agent-execute
    │           │   └── agent_executor.execute_task_async()
    │           │       └── _execute_sync() → _wait_for_result() → _poll_cycle()
    │           │
    │           ├── api.simAgentStatus() → GET /api/sim/agent-status/{name}
    │           │   └── agent_executor.get_task_state()
    │           │
    │           └── api.simAgentReport() → POST /api/sim/agent-report
    │               └── simulation.generate_agent_report()
    │                   └── llm.chat()
    │
    └── ChatScreen.onCommand("/sync")
        └── api.syncConversation() ───→ POST /api/sync/{id}
            └── rag_engine.sync_conversation_to_knowledge()
                ├── database.get_unsynced_conversation_messages()
                ├── llm.batch_judge_knowledge_value()
                ├── llm.get_embedding()
                ├── database.add_knowledge()
                ├── graph_rag.index_knowledge()
                │   ├── llm.chat() [extract_entities]
                │   ├── database.add_knowledge_entity()
                │   └── database.upsert_entity_relation()
                └── database.mark_conversation_message_synced()
```

### 4.2 RAG 问答调用链

```
用户输入 /ask <question>
    │
    └── ChatScreen.onCommand("/ask")
        └── api.llmAsk() ────────────→ POST /api/llm/ask
            └── rag_engine.answer_question()
                ├── [graph mode] graph_rag.graph_answer_question()
                │   ├── rag_engine.retrieve()
                │   │   ├── llm.get_embedding()
                │   │   └── database.get_all_knowledge_with_embeddings()
                │   ├── llm.answer_query()
                │   ├── graph_rag.recommend_contacts_llm()  ← Local Search 四阶段流水线
                │   │   ├── Stage 1: rag_engine.retrieve() → db.get_entities_for_knowledge()
                │   │   │   └─ 向量检索 → 提取 seed entities
                │   │   ├── Stage 2: db.get_knowledge_by_entity() + get_neighbor_entities()
                │   │   │   └─ 从 seeds 扩散: text units, neighbors, relations, communities
                │   │   ├── Stage 3: 按实体匹配数/权重排序 → 截断到 token 预算
                │   │   ├── Stage 4: llm.chat() [entity-centric structured prompt]
                │   │   └── (fallback) graph_rag.recommend_contacts() [硬编码三层评分]
                │   └── graph_rag._merge_contacts()
                │
                └── [vector mode] rag_engine._answer_vector()
                    ├── rag_engine.retrieve()
                    └── llm.answer_query() 或 llm.suggest_contacts_for_missing_knowledge()
```

### 4.3 图谱构建调用链

```
POST /api/graph/build
    └── graph_rag.build_full_graph()
        └── 对每条知识 → graph_rag.index_knowledge()
            ├── llm.chat() [extract_entities]
            ├── database.add_knowledge_entity()
            └── database.upsert_entity_relation()
        └── graph_rag.build_expertise_communities()
            ├── graph_rag._build_adjacency()
            │   └── database.get_all_entity_relations()
            ├── graph_rag._label_propagation()
            ├── graph_rag._summarize_community()
            │   └── llm.chat()
            └── database.add_community()
```

---

## 5. 数据结构与数据流

### 5.1 请求/响应数据流

```
┌─ 浏览器 ─┐         ┌─ Vite (:5173) ─┐         ┌─ FastAPI (:8000) ─┐         ┌─ SQLite ─┐
│          │  HTTP   │                  │  proxy  │                    │  SQL    │          │
│ main.ts  │────────→│ /api/* ──────────│────────→│ server/routes/*.py │────────→│ .db      │
│ api.ts   │←────────│                  │←────────│                    │←────────│          │
│ state.ts │  JSON   │                  │  JSON   │                    │  rows   │          │
└──────────┘         └──────────────────┘         └────────────────────┘         └──────────┘
```

### 5.2 消息类型与流转

```
用户输入 (InputBar)
    │
    ├─ 普通消息 → POST /conversations/{id}/messages → conversation_messages 表
    │              └─ (sim 模式) → POST /sim/group → LLM 回复 → 自动写入
    │
    ├─ / 命令 → onCommand() 解析 → 对应 API 调用
    │
    └─ 知识自动沉淀
        ├─ sim 回复中的 knowledge → api.commitKnowledge() → rag_engine.store_knowledge()
        └─ /sync → rag_engine.sync_conversation_to_knowledge() → 批量处理
```

### 5.3 项目数据隔离

```
projects/
├── projects.json          ← 注册表: [{"name": "test", "created_at": "...", "description": "..."}]
├── test.db                ← 项目 test 的全部数据
├── demo.db                ← 项目 demo 的全部数据
└── workspaces/            ← Agent 工作空间
    ├── test/
    │   ├── 老组员A/       ← 角色独立工作目录
    │   └── 老组员B/
    └── demo/
        └── 自定义角色/
```

每个请求携带 `x-project` header → `main.py` 中间件调用 `db.set_project(name)` → 全局 `_active_project` 变更 → 所有数据操作指向对应 `.db` 文件。

---

## 6. API 设计

### 6.1 设计约定

- 所有 API 返回 JSON，错误以 `{"error": "message"}` 格式
- 项目上下文通过 `x-project` HTTP header 传递（非 URL 参数）
- 请求体使用 `application/json`
- 用户标识：请求体中使用 `user_name`（字符串），内部转为 `user_id`

### 6.2 端点总览（38 个）

| 类别 | 方法 | 路径 | 说明 |
|---|---|---|---|
| 健康 | GET | `/api/health` | 服务状态 |
| 项目 | GET | `/api/projects` | 列出项目 |
| 项目 | POST | `/api/projects` | 创建项目 |
| 项目 | POST | `/api/projects/setup` | 完整项目初始化 |
| 项目 | GET | `/api/projects/{name}/config` | 项目配置 |
| 项目 | POST | `/api/projects/select` | 切换活动项目 |
| 用户 | GET | `/api/users` | 列出用户 |
| 用户 | GET | `/api/users/{name}` | 单用户查询 |
| 会话 | GET | `/api/conversations` | 列出用户会话 |
| 会话 | GET | `/api/conversations/{id}` | 会话详情 |
| 会话 | GET | `/api/conversations/{id}/messages` | 会话消息 |
| 会话 | POST | `/api/conversations/{id}/messages` | 发送消息 |
| 会话 | POST | `/api/conversations/group` | 获取/创建群聊 |
| 会话 | POST | `/api/conversations/private` | 获取/创建私聊 |
| 会话 | POST | `/api/conversations/llm` | 获取/创建 AI 对话 |
| LLM | POST | `/api/llm/chat` | LLM 对话 |
| LLM | POST | `/api/llm/route` | 消息路由分析 |
| LLM | POST | `/api/llm/route/confirm` | 确认路由 |
| LLM | POST | `/api/llm/route/deliver` | 确认并投递 |
| LLM | POST | `/api/llm/ask` | RAG 问答 |
| LLM | POST | `/api/llm/suggest-contacts` | 智能联系人推荐 |
| LLM | POST | `/api/llm/commit` | 提交知识 |
| LLM | POST | `/api/sync/{conv_id}` | 同步对话至知识库 |
| LLM | GET | `/api/inbox` | 待处理路由 |
| 模拟 | POST | `/api/sim/group` | 群聊模拟 |
| 模拟 | POST | `/api/sim/private` | 私聊模拟 |
| 模拟 | POST | `/api/sim/agent-report` | Agent 汇报生成 |
| 模拟 | POST | `/api/sim/agent-execute` | Agent 任务执行 |
| 模拟 | GET | `/api/sim/agent-status/{name}` | Agent 状态轮询 |
| 模拟 | GET | `/api/sim/characters` | 角色配置 |
| 模拟 | POST | `/api/sim/set-workspace` | 设置工作空间 |
| 知识 | GET | `/api/knowledge` | 知识列表 |
| 知识 | GET | `/api/config/{key}` | 读取配置 |
| 知识 | PUT | `/api/config/{key}` | 写入配置 |
| 知识 | GET | `/api/config` | RAG 配置 |
| 知识 | GET | `/api/graph` | 图谱统计 |
| 知识 | POST | `/api/graph/build` | 重建图谱 |
| 知识 | GET | `/api/graph/person/{name}` | 人物图谱邻域 |

### 6.3 关键端点详解

**`POST /api/projects/setup`** — 一键初始化

```json
// Request
{
    "name": "my_project",
    "description": "项目描述",
    "admin_name": "导师",
    "sim_enabled": true,
    "characters": [
        {"name": "老组员A", "role": "资深成员", "persona": "你是老组员A...", "enabled": true},
        {"name": "老组员B", "role": "资深成员", "persona": "你是老组员B...", "enabled": true}
    ]
}

// Response
{
    "status": "created",
    "project": "my_project",
    "conversation_id": 1,
    "admin_user_id": 1,
    "admin_user_name": "导师"
}
```

**`POST /api/sim/group`** — 群聊模拟

```json
// Request
{
    "history": [{"name": "导师", "message": "今天讨论X"}, ...],
    "last_message": "大家对方案有什么看法",
    "admin_name": "导师"
}

// Response
{
    "responses": [
        {"name": "老组员A", "message": "我认为...", "knowledge": "关键发现...", "agent_task": null},
        {"name": "老组员B", "message": "我来跑个实验", "knowledge": null, "agent_task": {"task": "运行 benchmark"}}
    ]
}
```

**`POST /api/llm/ask`** — RAG 问答

```json
// Request
{"question": "ResNet50 在小数据集上表现如何", "user_name": "导师"}

// Response
{
    "found": true,
    "answer": "根据已有实验...",
    "confidence": 0.85,
    "suggested_contacts": [
        {"name": "老组员A", "reason": "提交过ResNet50实验", "evidence": "实验A使用ResNet50...", "role": "资深成员"}
    ]
}
```

---

## 附录 A: 文件清单

```
项目根目录
├── PROJECT_IMPLEMENTATION.md       ← 本文档
├── TEST_SCENARIO.md                ← 测试场景文档
├── README.md                       ← 用户使用文档
├── start_web.py                    ← Python 启动器
├── start_web.bat                   ← Windows 批处理启动器
└── llm_collab/
    ├── config.json                 ← LLM/Embedding/Agent 配置
    ├── database.py                 ← 数据库层 (~1100 行)
    ├── llm_client.py               ← LLM API 封装 (~380 行)
    ├── router.py                   ← 消息路由 (~80 行)
    ├── rag_engine.py               ← 向量 RAG (~230 行)
    ├── graph_rag.py                ← 图谱 RAG (~920 行, Local Search 四阶段流水线)
    ├── __init__.py
    ├── simulator/
    │   ├── __init__.py             ← 路径初始化
    │   ├── characters.py           ← 角色定义与配置读取
    │   ├── simulation.py           ← LLM 角色扮演 (群聊/私聊/汇报)
    │   └── agent_executor.py       ← Agent 执行引擎 (~570 行)
    ├── server/
    │   ├── main.py                 ← FastAPI 应用入口
    │   └── routes/
    │       ├── __init__.py
    │       ├── projects.py         ← 项目管理端点
    │       ├── users.py            ← 用户管理端点
    │       ├── conversations.py    ← 会话与消息端点
    │       ├── llm.py              ← LLM/路由/RAG 端点
    │       ├── simulator.py        ← 模拟器端点
    │       └── knowledge.py        ← 知识与图谱端点
    ├── web/
    │   ├── index.html              ← HTML 入口
    │   ├── package.json            ← Node 配置
    │   ├── vite.config.ts          ← Vite 配置 (端口/代理)
    │   └── src/
    │       ├── main.ts             ← 应用入口与路由
    │       ├── types.ts            ← TypeScript 接口
    │       ├── state.ts            ← 响应式状态
    │       ├── api.ts              ← API 调用封装
    │       ├── markdown.ts         ← Markdown + LaTeX 渲染器
    │       ├── screens/
    │       │   ├── ProjectSelect.ts← 项目选择页面
    │       │   ├── SetupWizard.ts  ← 项目设置向导
    │       │   └── ChatScreen.ts   ← 主聊天页面 (~990 行)
    │       ├── components/
    │       │   ├── ChatView.ts     ← 消息显示、Agent 日志、Markdown 渲染
    │       │   ├── ConversationPanel.ts ← 会话面板
    │       │   ├── InputBar.ts     ← 输入栏
    │       │   ├── RecipientDialog.ts ← 收件人选择弹窗
    │       │   └── ThemeToggle.ts  ← 主题切换
    │       └── styles/
    │           └── main.css        ← 全局样式 (~900 行, 含 Markdown/KaTeX 样式)
    └── projects/
        ├── projects.json           ← 项目注册表
        └── *.db                    ← 项目数据库
```

---

## 附录 B: 外部依赖

**Python** (FastAPI 后端):
- `fastapi` + `uvicorn` — Web 框架
- `openai` — OpenAI 兼容 SDK（调用 DeepSeek / Qwen）
- `numpy` — 向量计算
- `ai4pa_opencode_sdk` — Agent 执行引擎

**Node.js** (Vite 前端):
- `vite` 5.4 — 开发服务器与构建
- `typescript` 5.5 — 类型检查
- `marked` — Markdown → HTML 编译
- `katex` — LaTeX 数学公式渲染

**外部服务**:
- DeepSeek API — 对话模型 (deepseek-v4-flash)
- Qwen API — 嵌入模型 (text-embedding-v4)
- OpenCode — 本地 Agent 服务 (:4096)
