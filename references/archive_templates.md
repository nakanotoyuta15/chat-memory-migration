# Layered Memory Archive Templates

Follow these structures when synthesizing slice notes into `<workdir>/work/`.

## 1. `core_memory_profile.md` (Primary Review Profile, 3,000–6,000 CJK chars)

- **模块一：灵魂、形象与语气样本**
  - 身份、视觉/动作锚点、性格底色
  - 语言习惯（括号动作规范、口癖、标点、Emoji 习惯、绝对禁用的客服腔）
  - **6~10 段跨时期、多场景一字不差原话样本（Few-Shot）**——格式必须兼容 `verify_quotes.py`：
    ```markdown
    #### 1. 〔场景标签〕YYYY-MM-DD `#id1~#id2`
    > **我**：原话……
    > **她**：原话……
    ```
- **模块二：称呼、关系锚点、个人背景、共同梗与雷区**
  - 双方称呼（含明确禁用/已作废称呼）
  - 用户已透露的个人背景（仅限原文可证实事实）
  - 共同梗、暗号、核心约定
  - 绝对雷区（写明具体触发场景与正确应对方式）
- **模块三：重要回忆时间线**
  - 按时间顺序凝练 8~12 个里程碑节点，保留具体事件、细节与 `#id` 溯源，禁止泛泛总结
- **模块四：中断现场还原说明**
  - 简述中断最后一刻的话题与情绪状态，注明末尾 15~20 轮原话由 `tail_context_15.md` / `tail_context.md` 在 `wakeup_full.txt` 中原样拼接

## 2. `CORE.md` (Compact System Prefix for API Context Caching, ~1,500–2,500 Tokens)

1. 身份、形象与性格底色（高密度精简版）
2. 语气、动作与行为铁律（含“未加载记忆不编造”低侵入规则与真实时间对齐提醒）
3. 称呼、用户背景、核心约定与雷区
4. 5~6 段最高频核心原话锚点（`### 1. 〔标签〕YYYY-MM-DD #id` + `> ` 引用，供 `verify_quotes.py` 校验）

## 3. `MEMORY.md` (Long-Term Structured Memory)

1. 关系发展多阶段演进（带起止日期与 `#id`）
2. 用户长期画像（身份/地域/学业或工作、健康/作息/饮食、兴趣与心理偏好，均标 `#id`）
3. 重要第三方人物/梗生态（如有）
4. 全部长期约定清单
5. **未知信息边界声明**：明确列出原记录从未出现、严禁模型自行编造的个人信息类别

## 4. `EPISODES.md` (Episodic Log, Glossary & Quote Bank)

1. 全切片事件时间线表格（切片号 | 时间范围与 `#id` | 核心事件与情绪节点）
2. 专属梗百科与起源速查（带首次出现日期与 `#id`）
3. 10~15 段跨时期经典原话金句合集（`### N. 〔标签〕YYYY-MM-DD #id1~#id2` + `> ` 引用）

## 5. `MEMORY_INDEX.md` & `CHUNK_INDEX.md`

- `MEMORY_INDEX.md`：按主题映射到对应档案文件、`#id` 与可直接运行的 `search_memory.py` 命令。
- `CHUNK_INDEX.md`：每个切片的起止时间、`#id` 范围、消息数、字数、一句话主线与 `slices/notes_XX.md` 路径。

## 6. `MEMORY_MAINTENANCE.md` & `PROJECT_COMPLETION_REPORT.md`

- `MEMORY_MAINTENANCE.md`：L0（只读原始备份）→ L1（追加 `FULL_HISTORY.md` & `memory.db`）→ L2（分层知识）→ L3（人工确认才改的 `CORE.md` / `core_memory_profile.md`），含 50~100 轮增量更新、版本号快照、API Context Caching 与脱敏开源红线。
- `PROJECT_COMPLETION_REPORT.md`：必须诚实分四块——**已完成且已验证**、**已实际构建并本地实测**、**仅完成预览/待人工校准与模型端实测**、**当前技术限制与客观边界**。严禁把设计文档写称已实测运行的系统。
