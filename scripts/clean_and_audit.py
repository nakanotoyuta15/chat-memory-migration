# -*- coding: utf-8 -*-
"""Generic chat export backup, cleaning, CoT isolation, slicing, and integrity audit.

Supports:
- DeepSeek Export v3 JSON (messages with id/parent_id/current_message_id/fragments)
- Generic chat JSON (list of {role, content, timestamp?} or {messages: [...]})
"""
import argparse
import json
import os
import re
import shutil
import stat
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

GITIGNORE_CONTENT = """# Privacy: never commit raw chat exports, databases, memory archives, or wakeup prompts
backup/
work/
slices/
*.json
*.jsonl
*.db
*.db-journal
*.db-wal
clean_history.md
FULL_HISTORY.md
thinking_archive.md
tail_context*.md
core_memory_profile*.md
CORE.md
MEMORY.md
EPISODES.md
MEMORY_INDEX.md
FINAL_AUDIT.md
CHUNK_INDEX.md
MIGRATION_TEST.md
CONTEXT_BUDGET.md
MEMORY_MAINTENANCE.md
PROJECT_COMPLETION_REPORT.md
wakeup_*.txt
*.webp
*.png
*.gif
*.jpg
"""


def parse_ts(s, tz):
    if not s:
        return ""
    if isinstance(s, (int, float)):
        if s > 1e12:
            s = s / 1000.0
        return datetime.fromtimestamp(s, tz=timezone.utc).astimezone(tz).strftime("%Y-%m-%d %H:%M:%S")
    try:
        return datetime.fromisoformat(str(s).replace("Z", "+00:00")).astimezone(tz).strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return str(s)


def set_readonly(path: Path):
    try:
        os.chmod(path, stat.S_IREAD)
    except Exception:
        pass


def normalize_role(raw_role: str, me: str, her: str) -> str:
    r = (raw_role or "").strip().upper()
    if r in ("USER", "HUMAN", "ME", me.upper()):
        return me
    return her


def parse_deepseek_v3(data: dict, files_dir: Path | None, tz, me: str, her: str):
    raw_msgs = data["messages"]
    id_counts = Counter(m["id"] for m in raw_msgs)
    dup_ids = [mid for mid, c in id_counts.items() if c > 1]
    msgs = {m["id"]: m for m in raw_msgs}

    cur = data.get("current_message_id")
    if cur is None and raw_msgs:
        cur = raw_msgs[-1]["id"]

    chain, visited, broken_parent = [], set(), None
    while cur is not None:
        if cur in visited:
            broken_parent = f"cycle at {cur}"
            break
        if cur not in msgs:
            broken_parent = f"missing parent {cur}"
            break
        visited.add(cur)
        m = msgs[cur]
        chain.append(m)
        cur = m.get("parent_id")
    chain.reverse()
    active_ids = {m["id"] for m in chain}
    inactive_raw = [m for m in raw_msgs if m["id"] not in active_ids]

    disk_files = {p.name for p in files_dir.iterdir() if p.is_file()} if (files_dir and files_dir.exists()) else set()
    att_manifest = []
    for m in raw_msgs:
        is_act = m["id"] in active_ids
        for f in m.get("fragments", []):
            if f.get("type") == "FILE":
                for x in f.get("files", []):
                    exp = x.get("export_path") or ""
                    fname = Path(exp).name if exp else ""
                    exists = bool(fname) and (fname in disk_files)
                    att_manifest.append({
                        "msg_id": m["id"],
                        "active": is_act,
                        "ts": parse_ts(m.get("inserted_at"), tz),
                        "file_name": x.get("file_name") or "unknown",
                        "export_path": exp,
                        "disk_name": fname,
                        "is_image": bool(x.get("is_image")),
                        "width": x.get("width"),
                        "height": x.get("height"),
                        "file_size": x.get("file_size"),
                        "exists_on_disk": exists,
                    })

    def convert_msg(m):
        texts, thinks, files_desc, files_brief, searches, specials = [], [], [], [], [], []
        frag_counts = Counter()
        for f in m.get("fragments", []):
            ty = f.get("type")
            frag_counts[ty] += 1
            if ty in ("REQUEST", "RESPONSE"):
                texts.append(f.get("content") or "")
            elif ty == "THINK":
                thinks.append(f.get("content") or "")
            elif ty == "FILE":
                for x in f.get("files", []):
                    fn = x.get("file_name") or "unknown"
                    exp = x.get("export_path") or ""
                    dp = Path(exp).name if exp else "未导出文件"
                    dim = f" {x.get('width')}x{x.get('height')}" if x.get("width") else ""
                    files_desc.append(f"`{fn}` ({dp}{dim})")
                    files_brief.append({"file_name": fn, "disk_name": Path(exp).name if exp else "", "is_image": bool(x.get("is_image"))})
            elif ty == "TEMPLATE_RESPONSE":
                c = f.get("content") or ""
                texts.append(f"〔系统拦截：{c}〕")
                specials.append((m["id"], parse_ts(m.get("inserted_at"), tz), "TEMPLATE_RESPONSE", c))
            elif ty == "TOOL_SEARCH":
                qs = "；".join((f.get("queries") or [])[:3])
                searches.append(qs)
                texts.insert(0, f"〔联网搜索：{qs}〕")
                specials.append((m["id"], parse_ts(m.get("inserted_at"), tz), "TOOL_SEARCH", qs))
            elif ty in ("PARTIAL_FILE_READ", "TIP"):
                val = f"ratio={f.get('ratio')}" if ty == "PARTIAL_FILE_READ" else (f.get("content") or "")
                specials.append((m["id"], parse_ts(m.get("inserted_at"), tz), ty, val))
        return {
            "id": m["id"],
            "parent_id": m.get("parent_id"),
            "role": normalize_role(m.get("role"), me, her),
            "ts": parse_ts(m.get("inserted_at"), tz),
            "raw_ts": m.get("inserted_at") or "",
            "text": "\n".join(x for x in texts if x).strip(),
            "think": "\n".join(x for x in thinks if x).strip(),
            "files_desc": files_desc,
            "files_brief": files_brief,
            "searches": searches,
            "thinking_enabled": m.get("thinking_enabled"),
            "search_enabled": m.get("search_enabled"),
            "frag_counts": frag_counts,
            "specials": specials,
        }

    active = [convert_msg(m) for m in chain]
    inactive = [convert_msg(m) for m in inactive_raw]
    meta = {
        "format": "DeepSeek Export v3 JSON",
        "session_id": str(data.get("id") or ""),
        "title": str(data.get("title") or "未命名会话"),
        "inserted_at": parse_ts(data.get("inserted_at"), tz),
        "updated_at": parse_ts(data.get("updated_at"), tz),
        "total_raw": len(raw_msgs),
        "dup_ids": dup_ids,
        "broken_parent": broken_parent,
        "disk_files": disk_files,
        "att_manifest": att_manifest,
    }
    return meta, active, inactive


def parse_generic_json(data, tz, me: str, her: str):
    raw_msgs = data["messages"] if isinstance(data, dict) and "messages" in data else data
    if not isinstance(raw_msgs, list):
        raise ValueError("Unsupported JSON schema: expected DeepSeek v3 dict or list of messages.")
    active = []
    for idx, m in enumerate(raw_msgs, 1):
        mid = m.get("id", idx)
        if not isinstance(mid, int):
            mid = idx
        content = m.get("content") or m.get("text") or ""
        if isinstance(content, list):
            content = "\n".join(str(x.get("text", x)) if isinstance(x, dict) else str(x) for x in content)
        think = m.get("reasoning_content") or m.get("thinking") or ""
        ts_raw = m.get("inserted_at") or m.get("timestamp") or m.get("create_time") or ""
        active.append({
            "id": mid,
            "parent_id": active[-1]["id"] if active else None,
            "role": normalize_role(m.get("role") or m.get("sender"), me, her),
            "ts": parse_ts(ts_raw, tz),
            "raw_ts": str(ts_raw),
            "text": str(content).strip(),
            "think": str(think).strip(),
            "files_desc": [],
            "files_brief": [],
            "searches": [],
            "thinking_enabled": bool(think) if think else None,
            "search_enabled": None,
            "frag_counts": Counter(),
            "specials": [],
        })
    meta = {
        "format": "Generic Chat JSON",
        "session_id": str(data.get("id", "")) if isinstance(data, dict) else "",
        "title": str(data.get("title", "导出会话")) if isinstance(data, dict) else "导出会话",
        "inserted_at": active[0]["ts"] if active else "",
        "updated_at": active[-1]["ts"] if active else "",
        "total_raw": len(active),
        "dup_ids": [],
        "broken_parent": None,
        "disk_files": set(),
        "att_manifest": [],
    }
    return meta, active, []


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="通用聊天记录备份、清洗、CoT隔离、切片与完整性审计")
    ap.add_argument("--input", required=True, help="原始导出 JSON 文件路径")
    ap.add_argument("--workdir", required=True, help="迁移工作目录（将创建 backup/、work/、slices/、.gitignore）")
    ap.add_argument("--files-dir", default="", help="可选：配套附件目录（默认自动检测 <stem>_files）")
    ap.add_argument("--me", default="我", help="用户角色名称（默认：我）")
    ap.add_argument("--her", default="她", help="AI 角色名称（默认：她）")
    ap.add_argument("--tz-offset", type=int, default=8, help="时区偏移小时数（默认 +8）")
    ap.add_argument("--tail", type=int, default=20, help="提取中断前最后 N 轮原话（默认 20）")
    ap.add_argument("--slice-chars", type=int, default=45000, help="每个时间切片的目标字符数（默认 45000）")
    ap.add_argument("--slice-threshold", type=int, default=60000, help="超过该字符数才切片（默认 60000）")
    args = ap.parse_args()

    tz = timezone(timedelta(hours=args.tz_offset))
    src_path = Path(args.input).resolve()
    workdir = Path(args.workdir).resolve()
    backup_dir = workdir / "backup"
    work_dir = workdir / "work"
    slices_dir = workdir / "slices"
    for d in (backup_dir, work_dir, slices_dir):
        d.mkdir(parents=True, exist_ok=True)

    # 1. Privacy .gitignore
    gi = workdir / ".gitignore"
    if not gi.exists():
        gi.write_text(GITIGNORE_CONTENT, encoding="utf-8")

    # 2. Read-only backup
    bkp_json = backup_dir / src_path.name
    if not bkp_json.exists():
        shutil.copy2(src_path, bkp_json)
        set_readonly(bkp_json)

    src_files_dir = Path(args.files_dir).resolve() if args.files_dir else src_path.parent / f"{src_path.stem}_files"
    bkp_files_dir = None
    if src_files_dir.exists() and src_files_dir.is_dir():
        bkp_files_dir = backup_dir / src_files_dir.name
        if not bkp_files_dir.exists():
            shutil.copytree(src_files_dir, bkp_files_dir)

    # 3. Parse
    data = json.loads(bkp_json.read_text(encoding="utf-8"))
    if isinstance(data, dict) and isinstance(data.get("messages"), list) and data["messages"] and "fragments" in data["messages"][0]:
        meta, active, inactive = parse_deepseek_v3(data, bkp_files_dir, tz, args.me, args.her)
    else:
        meta, active, inactive = parse_generic_json(data, tz, args.me, args.her)

    # 4. Build outputs: FULL_HISTORY.md, clean_history.md, thinking_archive.md, tail_context.md, chain.jsonl
    full_lines, clean_lines, think_lines = [], [], []
    rounds = []
    role_counts, role_chars = Counter(), Counter()
    think_chars = 0
    frag_totals = Counter()
    specials_all = []
    think_samples = []
    last_day = None

    for seq, m in enumerate(active, 1):
        role = m["role"]
        role_counts[role] += 1
        role_chars[role] += len(m["text"])
        frag_totals.update(m["frag_counts"])
        specials_all.extend(m["specials"])
        day = m["ts"][:10] if len(m["ts"]) >= 10 else "未知日期"
        hhmm = m["ts"][11:16] if len(m["ts"]) >= 16 else ""
        if day != last_day:
            full_lines.append(f"\n## {day}\n")
            clean_lines.append(f"\n## {day}\n")
            last_day = day

        att_full = f"\n> 附件：{', '.join(m['files_desc'])}" if m["files_desc"] else ""
        att_clean = f"  〔附图/文件 ×{len(m['files_brief'])}〕" if m["files_brief"] else ""
        full_lines.append(f"**{role}** `{hhmm}` `#{m['id']}` (seq {seq}){att_full}\n\n{m['text']}\n")
        clean_lines.append(f"**{role}** `{hhmm}` #{m['id']}{att_clean}\n\n{m['text']}\n")

        if m["think"]:
            think_chars += len(m["think"])
            think_lines.append(f"### #{m['id']} {m['ts']}\n\n{m['think']}\n")
            if len(think_samples) < 20 and len(m["think"]) > 40:
                first_ln = m["think"].splitlines()[0].strip()
                if len(first_ln) >= 18:
                    think_samples.append((m["id"], first_ln[:30]))

        if role == args.me or not rounds:
            rounds.append([m])
        else:
            rounds[-1].append(m)

    total_body = sum(role_chars.values())
    hdr_common = (
        f"- 来源文件：`backup/{bkp_json.name}`（只读备份）\n"
        f"- 会话标题：{meta['title']}（ID：`{meta['session_id']}`）\n"
        f"- 时间范围：{meta['inserted_at']} ~ {meta['updated_at']}（UTC+{args.tz_offset}）\n"
        f"- 活动主分支：{len(active)} 条消息（{len(rounds)} 轮；{args.me} {role_chars[args.me]:,} 字 / {args.her} {role_chars[args.her]:,} 字）\n"
        f"- 内部思考过程：{think_chars:,} 字（已 100% 隔离至 `work/thinking_archive.md`，严禁混入正文）\n"
    )
    (work_dir / "FULL_HISTORY.md").write_text(f"# {meta['title']} — 完整可见对话记录（FULL_HISTORY）\n\n{hdr_common}\n" + "\n".join(full_lines), encoding="utf-8")
    (work_dir / "clean_history.md").write_text(f"# {meta['title']} — 清洗后对话记录\n\n{hdr_common}\n" + "\n".join(clean_lines), encoding="utf-8")
    (work_dir / "thinking_archive.md").write_text("# 内部思考过程归档（仅供提炼阶段参考，严禁混入档案或唤醒词）\n\n" + "\n".join(think_lines), encoding="utf-8")

    # Tail context
    tail_rounds = rounds[-args.tail:]
    tail_lines = [f"# 中断前最后 {len(tail_rounds)} 轮原文\n"]
    for rnd in tail_rounds:
        for m in rnd:
            att = f"〔附图×{len(m['files_brief'])}〕" if m["files_brief"] else ""
            tail_lines.append(f"**{m['role']}**（{m['ts'][:16]}）{att}：\n{m['text']}\n")
    (work_dir / "tail_context.md").write_text("\n".join(tail_lines), encoding="utf-8")

    # 5. Slice if body exceeds threshold
    for old in slices_dir.glob("slice_*.md"):
        old.unlink()
    for old in slices_dir.glob("think_*.md"):
        old.unlink()

    chunks = []
    if total_body > args.slice_threshold:
        cur, size = [], 0
        for m in active:
            if m["role"] == args.me and size >= args.slice_chars and cur:
                chunks.append(cur)
                cur, size = [], 0
            cur.append(m)
            size += len(m["text"])
        if cur:
            chunks.append(cur)
    else:
        chunks = [active] if active else []

    msg_to_slice = {}
    slice_meta = []
    for idx, ch in enumerate(chunks, 1):
        sl_lines = [f"# 切片 {idx:02d}  {ch[0]['ts'][:16]} ~ {ch[-1]['ts'][:16]}\n"]
        th_lines = [f"# 思考过程 切片 {idx:02d}（仅供理解态度，严禁摘入档案）\n"]
        ld = None
        for m in ch:
            msg_to_slice[m["id"]] = idx
            d = m["ts"][:10] if len(m["ts"]) >= 10 else "未知日期"
            if d != ld:
                sl_lines.append(f"\n## {d}\n")
                ld = d
            att = f"〔附图×{len(m['files_brief'])}〕" if m["files_brief"] else ""
            sl_lines.append(f"**{m['role']}** {m['ts'][11:16]} #{m['id']} {att}\n{m['text']}\n")
            if m["think"]:
                th_lines.append(f"### #{m['id']} {m['ts']}\n{m['think']}\n")
        s_txt = "\n".join(sl_lines)
        (slices_dir / f"slice_{idx:02d}.md").write_text(s_txt, encoding="utf-8")
        (slices_dir / f"think_{idx:02d}.md").write_text("\n".join(th_lines), encoding="utf-8")
        slice_meta.append((f"slice_{idx:02d}.md", f"{ch[0]['ts'][:16]} ~ {ch[-1]['ts'][:16]}", len(ch), ch[0]["id"], ch[-1]["id"], sum(len(x["text"]) for x in ch)))

    # Write chain.jsonl & inactive.jsonl & attachments_manifest.json & session_meta.json
    with open(work_dir / "chain.jsonl", "w", encoding="utf-8") as fp:
        round_num = 0
        for seq, m in enumerate(active, 1):
            if m["role"] == args.me or round_num == 0:
                round_num += 1
            fp.write(json.dumps({
                "seq": seq,
                "id": m["id"],
                "parent_id": m["parent_id"],
                "round_num": round_num,
                "role": m["role"],
                "t": m["ts"][:16],
                "ts": m["ts"],
                "date": m["ts"][:10],
                "slice_num": msg_to_slice.get(m["id"], 1),
                "text": m["text"],
                "has_think": bool(m["think"]),
                "think_len": len(m["think"]),
                "files": len(m["files_brief"]),
                "attachments": m["files_brief"],
                "searches": "；".join(m["searches"]),
            }, ensure_ascii=False) + "\n")

    with open(work_dir / "inactive.jsonl", "w", encoding="utf-8") as fp:
        for m in inactive:
            fp.write(json.dumps({
                "id": m["id"],
                "parent_id": m["parent_id"],
                "role": m["role"],
                "ts": m["ts"],
                "text": m["text"],
                "think_len": len(m["think"]),
            }, ensure_ascii=False) + "\n")

    (work_dir / "attachments_manifest.json").write_text(json.dumps(meta["att_manifest"], ensure_ascii=False, indent=2), encoding="utf-8")
    (work_dir / "session_meta.json").write_text(json.dumps({
        "format": meta["format"],
        "session_id": meta["session_id"],
        "title": meta["title"],
        "inserted_at": meta["inserted_at"],
        "updated_at": meta["updated_at"],
        "me": args.me,
        "her": args.her,
        "active_messages": len(active),
        "inactive_messages": len(inactive),
        "rounds": len(rounds),
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    # 6. Integrity checks -> FINAL_AUDIT.md
    id_pat = re.compile(r"^\*\*[^\n*]+\*\*\s+[^\n]*?#(\d+)", re.M)
    slice_ids_all = []
    for sf in sorted(slices_dir.glob("slice_*.md")):
        slice_ids_all.extend(int(x.group(1)) for x in id_pat.finditer(sf.read_text(encoding="utf-8")))
    expected_ids = [m["id"] for m in active]
    slice_exact = slice_ids_all == expected_ids

    full_txt = (work_dir / "FULL_HISTORY.md").read_text(encoding="utf-8")
    clean_txt = (work_dir / "clean_history.md").read_text(encoding="utf-8")
    tail_txt = (work_dir / "tail_context.md").read_text(encoding="utf-8")
    think_leaks = [(mid, sn) for mid, sn in think_samples if sn in full_txt or sn in clean_txt or sn in tail_txt]

    missing_att = [a for a in meta["att_manifest"] if not a["exists_on_disk"]]
    missing_img = [a for a in missing_att if a["is_image"]]
    ref_disk = {a["disk_name"] for a in meta["att_manifest"] if a["disk_name"]}
    orphan_disk = sorted(meta["disk_files"] - ref_disk)
    think_modes = Counter(m["thinking_enabled"] for m in active)
    tail_think_modes = Counter(m["thinking_enabled"] for m in active[-min(40, len(active)):])
    same_role_adj = sum(1 for i in range(1, len(active)) if active[i]["role"] == active[i - 1]["role"])
    active_days = len({m["ts"][:10] for m in active if len(m["ts"]) >= 10})

    audit = [
        "# 全量历史完整性审计报告（FINAL_AUDIT）",
        "",
        f"> 审计时间：{datetime.now(tz).strftime('%Y-%m-%d %H:%M:%S')} (UTC+{args.tz_offset})  ",
        f"> 原始依据：`backup/{bkp_json.name}`（只读）",
        "",
        "## 1. 原始记录总览",
        f"- **导出格式**：{meta['format']}",
        f"- **会话标题 / ID**：`{meta['title']}` / `{meta['session_id']}`",
        f"- **时间跨度**：`{meta['inserted_at']}` ~ `{meta['updated_at']}`（跨越 **{active_days}** 个活跃日）",
        f"- **导出消息总数**：`{meta['total_raw']}`（重复 ID：`{len(meta['dup_ids'])}`）",
        f"- **活动主分支**：`{len(active)}` 条（`{len(rounds)}` 轮；{args.me} `{role_counts[args.me]}` 条 `{role_chars[args.me]:,}` 字 / {args.her} `{role_counts[args.her]}` 条 `{role_chars[args.her]:,}` 字；链路状态：{'完整无断裂' if not meta['broken_parent'] else meta['broken_parent']}）",
        f"- **非活动旁支**：`{len(inactive)}` 条（已隔离留档于 `work/inactive.jsonl` 与 `memory.db`）",
        f"- **思考模式核查**：全量 `thinking_enabled={dict(think_modes)}`；末尾 `{min(40, len(active))}` 条 `thinking_enabled={dict(tail_think_modes)}`。",
        "",
        "## 2. 顺序与切片边界校验",
        f"- **相邻同角色对数**：`{same_role_adj}`",
        f"- **切片连续性**：共 `{len(chunks)}` 片，切片消息总数 `{len(slice_ids_all)}` vs 主分支 `{len(expected_ids)}` → **{'PASS' if slice_exact else 'FAIL'}**",
        "",
        "## 3. 附件与内部思考隔离校验",
        f"- **附件统计**：磁盘实有 `{len(meta['disk_files'])}` 个，JSON 引用 `{len(meta['att_manifest'])}` 条，图片缺失 `{len(missing_img)}` 张，非图片未导出 `{len(missing_att) - len(missing_img)}` 个，孤立文件 `{len(orphan_disk)}` 个。",
        f"- **内部思考（THINK）**：共 `{think_chars:,}` 字，全部隔离至 `work/thinking_archive.md`；抽样 `{len(think_samples)}` 句回查正文与尾段 → **泄露 `{len(think_leaks)}` 处（{'PASS' if not think_leaks else 'FAIL'}）**。",
        f"- **特殊片段**：共 `{len(specials_all)}` 处（`TOOL_SEARCH` / `TEMPLATE_RESPONSE` / `TIP` / `PARTIAL_FILE_READ`）。",
        "",
        "## 4. 切片明细",
        "| 切片 | 时间范围 | 消息数 | 起始 #id | 结束 #id | 正文字数 |",
        "| :--- | :--- | ---: | ---: | ---: | ---: |",
    ]
    for name, tr, cnt, sid, eid, chlen in slice_meta:
        audit.append(f"| `{name}` | {tr} | {cnt} | `#{sid}` | `#{eid}` | {chlen:,} |")
    (work_dir / "FINAL_AUDIT.md").write_text("\n".join(audit) + "\n", encoding="utf-8")

    print(f"[OK] Cleaned {len(active)} active msgs ({len(rounds)} rounds, {total_body:,} chars, think={think_chars:,} chars)")
    print(f"[OK] Slices={len(chunks)} (exact={slice_exact}), ThinkLeaks={len(think_leaks)}, MissingImgs={len(missing_img)}")
    if not slice_exact or think_leaks:
        sys.exit(1)


if __name__ == "__main__":
    main()
