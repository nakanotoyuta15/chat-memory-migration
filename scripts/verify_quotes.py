# -*- coding: utf-8 -*-
"""Verify that verbatim quote blocks in memory markdown files match memory.db character-for-character."""
import argparse
import re
import sqlite3
import sys
from pathlib import Path


def check_file(path: Path, conn: sqlite3.Connection):
    text = path.read_text(encoding="utf-8")
    blocks = re.finditer(
        r"^#{3,4}\s+([^\n]*?#(\d+)[^\n]*)\n((?:>[^\n]*\n|\s*\n)+)",
        text,
        re.M,
    )
    total = passed = 0
    failures = []
    for m in blocks:
        header = m.group(1).strip()
        ids = [int(x) for x in re.findall(r"#(\d+)", header)]
        if not ids:
            continue
        lo, hi = min(ids), max(ids)
        rows = conn.execute(
            "SELECT msg_id, role, content FROM messages WHERE msg_id BETWEEN ? AND ? ORDER BY seq",
            (lo, hi),
        ).fetchall()
        corpus = "\n".join(r[2] for r in rows)
        quote_lines = [ln[1:].strip() for ln in m.group(3).splitlines() if ln.startswith(">")]
        segs = []
        for ql in quote_lines:
            ql = re.sub(r"^\*\*[^*]+\*\*[：:]\s*", "", ql).strip()
            if not ql or ql in ("……", "..."):
                continue
            for part in re.split(r"……+|\.{3,}", ql):
                p = part.strip()
                if len(p) >= 6:
                    segs.append(p)
        total += 1
        miss = [p for p in segs if p not in corpus]
        if not miss:
            passed += 1
        else:
            failures.append((header, miss))
    return total, passed, failures


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="核验记忆档案中全部原话引用与 memory.db 一字不差")
    ap.add_argument("--workdir", required=True, help="迁移工作目录（含 work/memory.db）")
    ap.add_argument("--db", default="", help="可选：指定 SQLite 路径")
    ap.add_argument("files", nargs="*", help="待校验 Markdown 文件（默认校验 core_memory_profile.md / CORE.md / EPISODES.md）")
    args = ap.parse_args()

    work = Path(args.workdir).resolve() / "work"
    db_path = Path(args.db).resolve() if args.db else work / "memory.db"
    targets = [Path(f).resolve() for f in args.files] if args.files else [
        work / "core_memory_profile.md",
        work / "CORE.md",
        work / "EPISODES.md",
    ]

    conn = sqlite3.connect(db_path)
    ok_all = True
    checked_any = False
    for p in targets:
        if not p.exists():
            print(f"[SKIP] {p.name} not found")
            continue
        checked_any = True
        total, passed, failures = check_file(p, conn)
        print(f"[{'PASS' if not failures else 'FAIL'}] {p.name}: {passed}/{total} quote blocks exact-verified")
        for hdr, miss in failures:
            ok_all = False
            print(f"  MISMATCH in {hdr}:")
            for seg in miss:
                print(f"    - {seg!r}")
    conn.close()
    if not checked_any or not ok_all:
        sys.exit(1)


if __name__ == "__main__":
    main()
