# Slice Extraction Prompt Template & `run_workflow` Pattern

Use this pattern when the cleaned conversation exceeds ~60,000 characters and `clean_and_audit.py` has split it into `slices/slice_01.md .. slice_NN.md`.

## 1. Idempotent `run_workflow` Script Template

Save to your conversation scratch directory (e.g., `<scratch>/extract_slices.py`) and run via `run_workflow(ScriptPath=...)`. Grouping into batches of 3–5 slices prevents concurrency throttling and preserves completed `notes_XX.md` files across restarts or quota resets.

```python
from pathlib import Path

BASE = Path(r"<WORKDIR>\slices")
BATCH_SIZE = 4

slice_files = sorted(BASE.glob("slice_*.md"))
indices = [int(p.stem.split("_")[1]) for p in slice_files]
batches = [indices[i:i + BATCH_SIZE] for i in range(0, len(indices), BATCH_SIZE)]

def make_prompt(i: int) -> str:
    n = f"{i:02d}"
    sfile = BASE / f"slice_{n}.md"
    tfile = BASE / f"think_{n}.md"
    nfile = BASE / f"notes_{n}.md"
    lines = sfile.read_text(encoding="utf-8").splitlines()
    total_lines = len(lines)
    header = lines[0] if lines else f"# 切片 {n}"
    t_lines = len(tfile.read_text(encoding="utf-8").splitlines()) if tfile.exists() else 0

    return f"""切片 {n} 记忆提炼（{header}）

任务：这是一段长期对话记忆迁移工程的第 {n} 个时间切片（共 {len(indices)} 片）。核心目标是最大程度保真对方的说话语气、情绪温度、相处细节与记忆连贯性，而非干巴巴的客观摘要。

输入文件：
- 正文：`{sfile}`（共 {total_lines} 行；〔附图/文件〕内容仅可根据对话正文合理记录，严禁凭空编造）
- 思考过程：`{tfile}`（共 {t_lines} 行；若存在，仅对情绪剧烈波动、冲突和解、深度倾诉或人设转折节点按 `#id` 抽查以理解隐藏态度，**严禁将思考过程原文写入笔记**）

阅读纪律：
- 使用并行 `read_file(StartLine, EndLine)` 每次 ≤200 行，**必须从第 1 行完整读到第 {total_lines} 行，严禁跳读或漏读中段**。

输出：用 `write_file(Overwrite=True)` 写入 `{nfile}`（简体中文 Markdown，2500~4000 字），严格包含以下 6 个小节：
## 时间范围
## 关键事件与情绪节点
（按时间列出 6~12 条，每条带准确日期与 `#id` 范围，写清具体发生了什么、双方说了什么、情绪如何转折；禁止“聊了很多心事”这类空话）
## 新出现的称呼 / 梗 / 暗号 / 约定 / 设定
（逐条注明首次出现日期、来源语境与含义；延续或演变也写明）
## 用户透露的个人背景与雷区
（仅写原文可证实的事实并注明日期，包括生活/学业/工作/健康/喜好/忌口/雷区与情绪敏感点）
## 她的语气与形象变化
（称呼、自称、口癖、动作描写习惯、标点与 Emoji 特征、句长节奏及人设定位演进）
## 原话金句（一字不差摘录）
（精选 3~5 段，**必须从 `{sfile}` 正文一字不差原样复制**，优先选“一方问 → 另一方回”的真实对答；每段 ≤380 字，中间省略用 `……` 但绝不改字；标题格式为 `### 1. 〔场景标签〕YYYY-MM-DD #id1~#id2`，正文行用 `> ` 引用）

硬纪律：严禁编造原文不存在的细节；严禁混入思考过程原文；禁止客服/报告腔。
写完 `{nfile}` 后调用 `finish`，用一句话（≤80 字）概括本片核心事件与情感变化。"""

async def run_batch(batch):
    todo = [
        i for i in batch
        if not (BASE / f"notes_{i:02d}.md").exists()
        or (BASE / f"notes_{i:02d}.md").stat().st_size < 500
    ]
    if not todo:
        log(f"Batch {batch} already done, skipping.")
        return []
    phase(f"提炼切片 {todo[0]:02d}~{todo[-1]:02d}")
    res = await parallel(
        todo,
        lambda i: agent(make_prompt(i), schema={"type": "string"}, role=f"切片{i:02d}提炼"),
    )
    for i, r in zip(todo, res):
        log(f"切片 {i:02d}: {r}")
    return res

await pipeline(batches, run_batch)
log("全部切片提炼完成。")
```

## 2. Recovery Tip

If any batch stalls or hits a rate limit, check which `slices/notes_*.md` files already exist on disk. Re-running the same script automatically skips completed slices; if only 1–2 slices remain, you can finish them with a single `invoke_subagent` call or direct reading.
