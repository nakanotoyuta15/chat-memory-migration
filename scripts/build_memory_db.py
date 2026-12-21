# -*- coding: utf-8 -*-
"""Build portable SQLite + FTS5 (trigram) search database from work/chain.jsonl."""
import argparse
import json
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="从清洗后的 chain.jsonl 构建 SQLite + FTS5 全量检索库")
    ap.add_argument("--workdir", required=True, help="迁移工作目录（含 work/chain.jsonl）")
    ap.add_argument("--db", default="", help="输出 SQLite 路径（默认 <workdir>/work/memory.db）")
    args = ap.parse_args()

    work = Path(args.workdir).resolve() / "work"
    chain_path = work / "chain.jsonl"
    inactive_path = work / "inactive.jsonl"
    att_path = work / "attachments_manifest.json"
    meta_path = work / "session_meta.json"
    db_path = Path(args.db).resolve() if args.db else work / "memory.db"

    if not chain_path.exists():
        raise FileNotFoundError(f"Missing {chain_path}; run clean_and_audit.py first.")

    if db_path.exists():
        db_path.unlink()

    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript(
        """
        CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);

        CREATE TABLE messages (
            seq INTEGER PRIMARY KEY,
            msg_id INTEGER UNIQUE NOT NULL,
            parent_id INTEGER,
            round_num INTEGER NOT NULL,
            role TEXT NOT NULL,
            ts TEXT NOT NULL,
            date TEXT NOT NULL,
            slice_num INTEGER,
            content TEXT NOT NULL,
            content_len INTEGER NOT NULL,
            has_think INTEGER NOT NULL,
            think_len INTEGER NOT NULL,
            attachment_count INTEGER NOT NULL,
            attachments_json TEXT NOT NULL,
            search_queries TEXT NOT NULL
        );
        CREATE INDEX idx_messages_date ON messages(date);
        CREATE INDEX idx_messages_role ON messages(role);
        CREATE INDEX idx_messages_slice ON messages(slice_num);

        CREATE VIRTUAL TABLE messages_fts USING fts5(
            content,
            content='messages',
            content_rowid='seq',
            tokenize='trigram'
        );

        CREATE TABLE attachments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            msg_id INTEGER NOT NULL,
            active INTEGER NOT NULL,
            ts TEXT NOT NULL,
            file_name TEXT,
            export_path TEXT,
            disk_name TEXT,
            is_image INTEGER NOT NULL,
            width INTEGER,
            height INTEGER,
            file_size INTEGER,
            exists_on_disk INTEGER NOT NULL
        );
        CREATE INDEX idx_att_msg ON attachments(msg_id);

        CREATE TABLE inactive_messages (
            msg_id INTEGER PRIMARY KEY,
            parent_id INTEGER,
            role TEXT NOT NULL,
            ts TEXT NOT NULL,
            content TEXT NOT NULL,
            think_len INTEGER NOT NULL
        );
        """
    )

    n_active = 0
    for line in chain_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        n_active += 1
        conn.execute(
            """INSERT INTO messages (
                seq, msg_id, parent_id, round_num, role, ts, date, slice_num,
                content, content_len, has_think, think_len, attachment_count,
                attachments_json, search_queries
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                r["seq"],
                r["id"],
                r.get("parent_id"),
                r["round_num"],
                r["role"],
                r.get("ts") or r.get("t") or "",
                r.get("date") or "",
                r.get("slice_num", 1),
                r["text"],
                len(r["text"]),
                1 if r.get("has_think") else 0,
                r.get("think_len", 0),
                r.get("files", 0),
                json.dumps(r.get("attachments", []), ensure_ascii=False),
                r.get("searches", ""),
            ),
        )

    n_inactive = 0
    if inactive_path.exists():
        for line in inactive_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            n_inactive += 1
            conn.execute(
                "INSERT INTO inactive_messages VALUES (?, ?, ?, ?, ?, ?)",
                (r["id"], r.get("parent_id"), r["role"], r.get("ts", ""), r["text"], r.get("think_len", 0)),
            )

    if att_path.exists():
        for a in json.loads(att_path.read_text(encoding="utf-8")):
            conn.execute(
                """INSERT INTO attachments (
                    msg_id, active, ts, file_name, export_path, disk_name,
                    is_image, width, height, file_size, exists_on_disk
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    a["msg_id"],
                    1 if a.get("active") else 0,
                    a.get("ts", ""),
                    a.get("file_name"),
                    a.get("export_path"),
                    a.get("disk_name"),
                    1 if a.get("is_image") else 0,
                    a.get("width"),
                    a.get("height"),
                    a.get("file_size"),
                    1 if a.get("exists_on_disk") else 0,
                ),
            )

    conn.execute("INSERT INTO messages_fts(messages_fts) VALUES('rebuild')")
    meta_dict = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
    meta_dict["built_at"] = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M:%S")
    conn.executemany("INSERT INTO meta VALUES (?, ?)", [(k, str(v)) for k, v in meta_dict.items()])
    conn.commit()
    conn.execute("INSERT INTO messages_fts(messages_fts) VALUES('optimize')")
    conn.commit()
    conn.execute("PRAGMA journal_mode=DELETE")
    conn.close()
    print(f"[OK] Built {db_path} ({db_path.stat().st_size:,} bytes): {n_active} active, {n_inactive} inactive")


if __name__ == "__main__":
    main()
