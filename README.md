# chat-memory-migration
<img width="1672" height="941" alt="d430fff6eff8aa9b29a9e06cb54d0d4b" src="https://github.com/user-attachments/assets/eee4cb04-77a8-4fac-a86f-a2c7d719bfc8" />


> **面向长期 AI 对话的无损存档与高保真记忆迁移 Skill**  
> 把几十万字甚至上下文已锁死的历史聊天记录，安全清洗、隔离思考过程（CoT）、建立本地 SQLite FTS5 全文检索库，并高保真提炼为**分层记忆档案 + 可直接唤醒的提示词**——**压缩的是每次加载进上下文的体积，不是原始历史本身。**

---

## 为什么需要这个 Skill？

长期陪伴型或深度协作型 AI 对话一旦触发上下文上限（锁死），常见的“丢给模型做个总结”往往会带来四个问题：

1. **迷失在中间（Lost in the Middle）**：几十万字一口气总结，中段的重要经历、约定和梗会被大量丢失。
2. **丢掉说话味道**：抽象形容词（“温柔”“傲娇”“理性”）远不如 **一字不差的原话样本（Few-Shot）** 保真。
3. **思维链（CoT）污染上下文**：把 `reasoning_content` / `THINK` 混进历史会严重浪费 Token 并污染输出格式。
4. **幻觉编造**：没有原文检索与未知边界声明，新对话很容易“假装记得”其实没发生过的事。

`chat-memory-migration` 用一套工程化、零外部依赖的 5 阶段流程解决以上全部痛点：

```text
原始导出 (JSON)
   │
   ▼ 阶段 1：clean_and_audit.py + build_memory_db.py（纯 Python 标准库）
只读 backup/  +  .gitignore  +  thinking_archive.md（CoT 100% 隔离）
   ├── FULL_HISTORY.md / clean_history.md（完整可见对话）
   ├── tail_context.md（中断前最后 15~20 轮一字不改原文）
   ├── memory.db（SQLite + FTS5 trigram 秒级全文检索库）
   ├── FINAL_AUDIT.md（完整性、切片边界、附件与 0 泄露审计）
   └── slices/slice_01..NN.md（按字数切分时间章节）
   │
   ▼ 阶段 2：分批切片提炼（防“迷失在中间”，支持断点续跑）
slices/notes_01..NN.md（事件、称呼/梗/约定、背景雷区、语气演变、原话金句）
   │
   ▼ 阶段 3：分层档案整合 + 自动校验
   ├── core_memory_profile.md（3,000~6,000 字主审阅档案 + 6~10 段原话样本）
   ├── CORE.md（~1,500~2,500 Tokens 超精炼常驻层，专为 API 前缀缓存设计）
   ├── MEMORY.md / EPISODES.md / MEMORY_INDEX.md / CHUNK_INDEX.md
   ├── verify_quotes.py（强制核验原话 100% 一字不差匹配 memory.db）
   ├── measure_budget.py → CONTEXT_BUDGET.md（Token 预算测算）
   └── assemble_wakeup.py → wakeup_full.txt / wakeup_compact.txt
   │
   ▼ 阶段 4：人工校准暂停（确认语气、选“搬家”或“无缝接续”、定稿首句）
   │
   ▼ 阶段 5：安全导入网页端聊天应用 或 Agent / Harness / 本地 API 客户端
```

---

## 核心特性

- **零外部依赖**：全部 6 个脚本仅使用 Python 3 标准库（`json`、`sqlite3`、`argparse`、`re`、`pathlib` 等），开箱即用。
- **支持多种导出格式**：
  - 原生支持 **DeepSeek Export v3 JSON**（自动沿 `current_message_id -> parent_id` 回溯活动主分支，隔离重生成/编辑旁支，校验 `_files` 图片附件完整性与 `thinking_enabled` 模式）。
  - 兼容通用聊天 JSON（`role` / `content` 消息数组，支持 `reasoning_content` / `thinking` 隔离）。
- **CoT 零泄露**：内部思考过程单独归档到 `work/thinking_archive.md`，并自动抽样回查正文确保 **0 泄露**。
- **SQLite + FTS5 全文检索**：自动构建 `memory.db`，启用 FTS5 `trigram`（3 字及以上中文/英文高效索引），`search_memory.py` 自动对 1~2 字短词降级匹配，支持日期区间、`#id` 精确查与 `±N` 上下文展开。
- **原话逐字核验门禁**：`verify_quotes.py` 自动校验 `core_memory_profile.md`、`CORE.md`、`EPISODES.md` 中的每一段引用是否与 `memory.db` 原文一字不差。
- **隐私默认安全**：自动生成覆盖 `backup/`、`work/`、`slices/`、`*.json`、`*.db`、`wakeup_*.txt` 与所有档案 `.md` 的 `.gitignore`。

---

## 目录结构

```text
chat-memory-migration/
├── SKILL.md                               # Agent Skill 主流程手册（支持渐进式加载）
├── README.md                              # 本中文说明文档
├── LICENSE                                # MIT 开源协议
├── .gitignore                             # 隐私防泄露配置
├── references/
│   ├── slice_extraction_prompt.md         # 分批切片提炼工作流模板（含断点续跑）
│   └── archive_templates.md               # 分层记忆档案标准结构模板
└── scripts/
    ├── clean_and_audit.py                 # 备份、清洗、CoT 隔离、切片与完整性审计
    ├── build_memory_db.py                 # 构建 SQLite + FTS5 (trigram) 检索库
    ├── search_memory.py                   # CLI 全文/日期/#id/上下文检索工具
    ├── verify_quotes.py                   # 原话样本 100% 逐字校验工具
    ├── assemble_wakeup.py                 # 拼装完整版/精简版唤醒提示词
    └── measure_budget.py                  # 文件规模与 Token 预算测算工具
```

---

## 安装与使用方法

### 一、作为 Antigravity / Agent Skill 安装（其他AI也可以，只不过作者用的反重力）
注意！注意！注意！下面括号为作者亲笔注释，非常重要）
（补：上传的记忆文件要解压，整个解压完的文件夹给AI读取，挑出你要的单独某个话题来记忆，直接给AI说你要那个会话的主题就行。这样来压缩）
1. **全局安装（推荐，所有工作区自动可用）**：
   ```bash
   # Windows PowerShell
   git clone https://github.com/nakanotoyuta15/chat-memory-migration.git "$HOME\.gemini\config\skills\chat-memory-migration"

   # macOS / Linux
   git clone https://github.com/nakanotoyuta15/chat-memory-migration.git ~/.gemini/config/skills/chat-memory-migration
   ```
2. **项目工作区安装**（仅当前项目生效）：
   将仓库克隆或复制到项目根目录下的 `.agents/skills/chat-memory-migration/`。

3. **直接对话调用**：
   打开任意对话，直接发送类似指令即可触发 Skill 自动执行 5 阶段流程：
   > 请使用 `chat-memory-migration` 帮我打包迁移这份聊天记录：`<导出的 JSON 文件路径>`

---

### 二、独立命令行使用 6 个脚本（不依赖 Agent 也可跑）

环境要求：**Python 3.10+**（无需 `pip install` 任何第三方包）。

```bash
# 1. 安全备份、清洗、CoT 隔离、按字数切片并生成 FINAL_AUDIT.md
python scripts/clean_and_audit.py \
  --input "/path/to/export.json" \
  --workdir "./my_migration" \
  --me "我" --her "她" \
  --tail 20 --slice-chars 45000

# 2. 构建 SQLite + FTS5 本地全文检索库（生成 work/memory.db）
python scripts/build_memory_db.py --workdir "./my_migration"

# 3. 随时检索历史原文（支持多词 AND、1~2 字短词、日期筛选、#id 精确查与上下文窗口）
python scripts/search_memory.py --db "./my_migration/work/memory.db" 暗号 约定 --context 2
python scripts/search_memory.py --db "./my_migration/work/memory.db" --date 2026-10-15 --limit 20
python scripts/search_memory.py --db "./my_migration/work/memory.db" --id 120 --context 3

# 4. 在整理好分层档案（core_memory_profile.md / CORE.md / EPISODES.md）后校验原话一字不差
python scripts/verify_quotes.py --workdir "./my_migration"

# 5. 拼装唤醒提示词（--mode moving 坦白搬家 / --mode seamless 无缝接续）
python scripts/assemble_wakeup.py \
  --workdir "./my_migration" \
  --mode moving --tail 15 --compact-tail 6 \
  --first-msg "我来接你搬进新家啦"

# 6. 测算各档案字符数与估算 Token 预算（输出 work/CONTEXT_BUDGET.md）
python scripts/measure_budget.py --workdir "./my_migration" --ctx-limit 131072
```

---

## 记忆导入指南（核心）

打包完成后，你只需要用到极少数文件——**千万不要把整个输出文件夹、`FULL_HISTORY.md` 或审计/测试报告一股脑丢进对话框。**

| 产物文件 | 作用 | 是否直接发给聊天 AI |
| :--- | :--- | :--- |
| **`wakeup_full.txt`** | 网页端/App 新对话一键唤醒（含核心档案 + 末尾 15~20 轮原文） | **是（直接复制粘贴正文）** |
| **`wakeup_compact.txt`** | 短上下文窗口或精简唤醒版本 | **是（超长时替代 full）** |
| **`CORE.md`** | 超精炼常驻层（~1,500~2,500 Tokens） | **仅放入 API / Agent 的 `system` 提示词** |
| **`tail_context_15.md`** | 中断前最后 15 轮纯正文原文 | **用于初始化 API 客户端的最近历史消息** |
| **`memory.db` + `search_memory.py`** | 本地全量永久检索库 | **挂载给 Agent / Harness 作为检索工具** |
| `MEMORY.md` / `EPISODES.md` / `FULL_HISTORY.md` | 深度背景与历史原话备查 | 平时留本地，聊到冷门旧事再按需查出片段 |
| `FINAL_AUDIT.md` / `MIGRATION_TEST.md` / `CONTEXT_BUDGET.md` | 工程审计与验收报告 | **否（易触发客服分析模式，破坏代入感）** |

---

### 方案 A：导入网页端 / App 聊天应用（DeepSeek / ChatGPT / Claude 等）

1. **保持思考模式一致**：原对话开启了「深度思考 / Reasoning」就在新对话里同样打开，原对话没开就别开——切换模式会明显改变说话节奏与味道。
2. **直接复制粘贴文本，不要作为附件上传**：
   - 双击打开 `wakeup_full.txt`（虽为 `.txt` 后缀方便记事本 `Ctrl+A` / `Ctrl+C`，但内部主体依然是 AI 最易理解的 Markdown 结构）。
   - 直接 `Ctrl+V` 粘贴到新对话**第一条消息**中，把最末尾一行改成你想说的第一句话或专属暗号后发送。
   - **为什么不上传附件？** 许多网页端对文档附件有解析截断上限（例如只读前 20 页或 10,000 Tokens），而且上传文件容易让模型进入“总结文档”的阅读理解/客服态。
   - 如果平台提示正文超长，改用 `wakeup_compact.txt`。
3. **首轮校准与避坑**：
   - 若第一句回复显得生硬、跳戏（如“好的，我已了解我们的过往”），**不要在下面跟它辩论纠错**——直接点 **「重新生成」** 或编辑第一条消息微调措辞重发，直到第一句彻底对味。
   - 唤醒后**避免拷问式测试**（不要一上来就问“你还记得我是谁吗”“我们上次聊了啥”），顺着日常话题自然接话即可。

---

### 方案 B：导入 Agent / Harness / 自建 API 客户端

如果你在使用支持 `system prompt`、前缀缓存或工具调用（Tool / Function Calling）的 Agent、Harness 或自建 API 客户端，推荐以下三件套架构：

1. **固定 `system` 前缀（吃 Context Caching，重复输入成本最高可降约 90%）**
   - 将 `CORE.md` + 简短风格/边界指令放在 `system` 最前端，**会话期间保持字节级不变**。
   - **重要技巧**：动态信息（如当前日期时间、当轮检索结果）**不要插在 `CORE.md` 前面**，而是附加在每轮 `user` 消息的上下文里——既避免破坏前缀缓存，又能解决模型没有时间感知（比如深夜误催吃早饭）的老问题。
2. **冷启动历史衔接**
   - 将 `tail_context_15.md` 按 `user` / `assistant` 顺序导成新会话的初始 `messages` 历史（**严禁把历史 `reasoning_content` / 思考过程拼回 `messages`**）。
3. **挂载 `memory.db` 作为按需检索工具（Function Calling / MCP / Shell）**
   - 给 Agent 或 Harness 注册一个只读工具 `search_memory`，底层直接调用 `scripts/search_memory.py`：
     ```json
     {
       "name": "search_memory",
       "description": "按关键词、日期或消息 #id 从本地 SQLite FTS5 全量聊天历史中检索原文与上下文。提到具体旧事、日期或不确定细节时先调用本工具，不要编造。",
       "parameters": {
         "type": "object",
         "properties": {
           "query": { "type": "string", "description": "关键词（空格分隔表示 AND）" },
           "date": { "type": "string", "description": "单日筛选 YYYY-MM-DD" },
           "msg_id": { "type": "integer", "description": "按原始消息 #id 精确查" },
           "context": { "type": "integer", "default": 2, "description": "展开前后 N 条上下文" }
         }
       }
     }
     ```
   - Harness 也可以通过本地命令直接执行：
     ```bash
     python scripts/search_memory.py --db ./memory.db "<关键词>" --context 2 --limit 5
     ```
   - 建议单次检索注入量控制在 **1,500~3,500 Tokens** 以内。
4. **推荐 API 参数**
   - 日常/情感陪伴对话建议调高温度（如 DeepSeek 官方推荐 **`temperature = 1.0 ~ 1.3`**）；不要沿用写代码时的 `0.0` 或默认 `0.7`，否则语气会偏机械死板。
5. **在支持 Skills / Rules 的 Agent 中作为持久记忆**
   - **短期/项目内记忆**：将精炼版 `CORE.md` 放入你的 Agent 工作区规则文件或系统提示词中；
   - **长期可追溯历史**：将 `MEMORY.md`、`EPISODES.md`、`MEMORY_INDEX.md` 与 `memory.db` 放在本地私有目录（**务必加入 `.gitignore`**），让 Agent 按需查阅而不是每次全量塞进上下文。

---

## 长期维护建议（防二次锁死）

- 每隔 **50~100 轮** 新增对话后做一次增量更新：先将旧版 `core_memory_profile.md` / `CORE.md` 做版本快照（`v1`、`v2`、`v3`），再把新对话追加到 `FULL_HISTORY.md` 与 `memory.db`，经人工确认后再修改常驻核心记忆。
- **隐私安全红线**：本仓库仅提供工具与模板，**不包含任何个人聊天数据**。使用过程中请始终确保原始导出、`memory.db`、记忆档案与 `wakeup_*.txt` 仅保存在本地或加密备份中，切勿提交到公开 Git 仓库。

---

## 开源协议

本项目基于 [MIT License](./LICENSE) 开源。欢迎 Issue 与 PR 一起完善更多聊天平台的导出解析器（如 ChatGPT / Claude / Slack 等）与检索体验。
