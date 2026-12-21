# -*- coding: utf-8 -*-
"""Measure file sizes & estimate tokens across all generated memory artifacts -> work/CONTEXT_BUDGET.md."""
import argparse
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

CJK_RE = re.compile(r"[\u4e00-\u9fff\u3040-\u30ff\u3400-\u4dbf]")
ASCII_WORD_RE = re.compile(r"[A-Za-z0-9_]")


def stats(path: Path):
    text = path.read_text(encoding="utf-8")
    n_total = len(text)
    n_cjk = len(CJK_RE.findall(text))
    n_ascii = len(ASCII_WORD_RE.findall(text))
    n_other = n_total - n_cjk - n_ascii
    est_tokens = int(round(n_cjk * 0.6 + n_ascii * 0.3 + n_other * 0.5))
    return {
        "name": path.name,
        "bytes": path.stat().st_size,
        "chars": n_total,
        "cjk": n_cjk,
        "est_tokens": est_tokens,
    }


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="测算各记忆档案规模与 Token 预算并生成 CONTEXT_BUDGET.md")
    ap.add_argument("--workdir", required=True, help="迁移工作目录")
    ap.add_argument("--ctx-limit", type=int, default=131072, help="目标模型上下文上限（默认 131072 = 128K）")
    ap.add_argument("--tz-offset", type=int, default=8, help="时区偏移小时数（默认 +8）")
    args = ap.parse_args()

    work = Path(args.workdir).resolve() / "work"
    tz = timezone(timedelta(hours=args.tz_offset))
    candidates = [
        ("常驻精简核心层（适合 API system 缓存）", work / "CORE.md"),
        ("标准主审阅档案（不含末尾原文）", work / "core_memory_profile.md"),
        ("长期记忆层（关系/偏好/约定）", work / "MEMORY.md"),
        ("事件与原话库（全阶段高光+梗百科）", work / "EPISODES.md"),
        ("跨层记忆索引", work / "MEMORY_INDEX.md"),
        ("切片导航索引", work / "CHUNK_INDEX.md"),
        ("中断前最后20轮原文", work / "tail_context.md"),
        ("中断前最后15轮原文", work / "tail_context_15.md"),
        ("唤醒词（完整迁移版）", work / "wakeup_full.txt"),
        ("唤醒词（精简上下文版）", work / "wakeup_compact.txt"),
        ("完整可见原始对话记录", work / "FULL_HISTORY.md"),
        ("独立隔离思考过程（严禁加载进新对话）", work / "thinking_archive.md"),
    ]
    rows = []
    for desc, p in candidates:
        if p.exists():
            s = stats(p)
            s["desc"] = desc
            rows.append(s)

    by = {r["name"]: r for r in rows}
    ctx = args.ctx_limit
    full_tk = by.get("wakeup_full.txt", {}).get("est_tokens", 0)
    compact_tk = by.get("wakeup_compact.txt", {}).get("est_tokens", 0)
    core_tk = by.get("CORE.md", {}).get("est_tokens", 0)
    tail20_tk = by.get("tail_context.md", {}).get("est_tokens", 0)
    hist_tk = by.get("FULL_HISTORY.md", {}).get("est_tokens", 0)

    lines = [
        "# 上下文 Token 预算与加载方案（CONTEXT_BUDGET）",
        "",
        f"> 测算时间：{datetime.now(tz).strftime('%Y-%m-%d %H:%M:%S')} (UTC+{args.tz_offset})｜基准窗口：`{ctx:,}` Tokens",
        "",
        "## 1. 估算方法与误差说明",
        "- 采用通用中英文经验换算率（参考 DeepSeek 官方文档：中日汉字 `×0.6`、ASCII 字母数字 `×0.3`、标点/换行/Emoji 保守按 `×0.5`）。",
        "- 预期误差约 **±12%~15%**，临界窗口场景请预留至少 15% 安全余量。",
        "",
        "## 2. 各档案文件规模与 Token 估算",
        "",
        "| 文件 | 用途 | 字符数 | 中日汉字数 | UTF-8 大小 | 估算 Tokens | 占目标窗口 |",
        "| :--- | :--- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for r in rows:
        lines.append(
            f"| `{r['name']}` | {r['desc']} | {r['chars']:,} | {r['cjk']:,} | {r['bytes']/1024:,.1f} KB | ~{r['est_tokens']:,} | {r['est_tokens']/ctx*100:.1f}% |"
        )

    lines += [
        "",
        "## 3. 推荐上下文加载策略",
        f"- **网页端 / App 新对话**：直接复制粘贴 `wakeup_full.txt`（~{full_tk:,} Tokens，仅占窗口 **{full_tk/ctx*100:.1f}%**），剩余约 ~{max(0, ctx - full_tk):,} Tokens 空间（相比原始 `FULL_HISTORY.md` ~{hist_tk:,} Tokens 大幅压缩加载体积）。",
        f"- **本地 API 客户端（配 `memory.db` 检索）**：将 `CORE.md`（~{core_tk:,} Tokens）固定置于 `system` 最前段吃前缀缓存（Context Caching），每轮按需从 `memory.db` 注入 1,500~3,500 Tokens 命中原文，并维护最近 12~20 轮纯正文滑动窗口（参考 `tail_context.md` ~{tail20_tk:,} Tokens，严禁拼入 `reasoning_content`）。",
        f"- **短上下文限制环境**：使用 `wakeup_compact.txt`（~{compact_tk:,} Tokens，占 {compact_tk/ctx*100:.1f}%）。",
    ]
    (work / "CONTEXT_BUDGET.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[OK] CONTEXT_BUDGET.md written ({len(rows)} files). full≈{full_tk}, compact≈{compact_tk}, core≈{core_tk}")


if __name__ == "__main__":
    main()
