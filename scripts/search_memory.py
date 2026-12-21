# -*- coding: utf-8 -*-
"""Zero-dependency CLI full-text & date/id retrieval over memory.db (SQLite FTS5 trigram + short-term LIKE fallback)."""
import argparse
import sqlite3
import sys
from pathlib import Path


def fts_escape(term: str) -> str:
    return '"' + term.replace('"', '""') + '"'


def query_messages(conn, query=None, date_from=None, date_to=None, role=None, msg_id=None, limit=10):
    if msg_id is not None:
        return conn.execute(
            "SELECT seq, msg_id, round_num, role, ts, slice_num, content, attachment_count FROM messages WHERE msg_id = ?",
            (msg_id,),
        ).fetchall()

    terms = [t.strip() for t in (query or "").split() if t.strip()]
    fts_terms = [t for t in terms if len(t) >= 3]
    short_terms = [t for t in terms if len(t) < 3]

    where, params = [], []
    if fts_terms:
        fts_expr = " AND ".join(fts_escape(t) for t in fts_terms)
        from_clause = "FROM messages m JOIN messages_fts f ON m.seq = f.rowid"
        where.append("messages_fts MATCH ?")
        params.append(fts_expr)
    else:
        from_clause = "FROM messages m"

    for st in short_terms:
        where.append("m.content LIKE ?")
        params.append(f"%{st}%")
    if date_from:
        where.append("m.date >= ?")
        params.append(date_from)
    if date_to:
        where.append("m.date <= ?")
        params.append(date_to)
    if role:
        where.append("m.role = ?")
        params.append(role)

    where_sql = ("WHERE " + " AND ".join(where)) if where else ""
    sql = f"""
        SELECT m.seq, m.msg_id, m.round_num, m.role, m.ts, m.slice_num, m.content, m.attachment_count
        {from_clause}
        {where_sql}
        ORDER BY m.seq ASC
        LIMIT ?
    """
    params.append(limit)
    return conn.execute(sql, params).fetchall()


def fetch_context(conn, seq: int, window: int):
    return conn.execute(
        """SELECT seq, msg_id, round_num, role, ts, slice_num, content, attachment_count
           FROM messages WHERE seq BETWEEN ? AND ? ORDER BY seq ASC""",
        (seq - window, seq + window),
    ).fetchall()


def resolve_default_db() -> Path:
    here = Path(__file__).resolve().parent
    for cand in (here / "memory.db", here.parent / "work" / "memory.db", Path.cwd() / "work" / "memory.db", Path.cwd() / "memory.db"):
        if cand.exists():
            return cand
    return here / "memory.db"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="检索 SQLite + FTS5 聊天记忆数据库")
    ap.add_argument("query", nargs="*", help="检索关键词（空格分隔表示 AND；支持任意长度中英文）")
    ap.add_argument("--db", default="", help="SQLite 数据库路径（默认自动查找 memory.db）")
    ap.add_argument("--from", dest="date_from", help="起始日期 YYYY-MM-DD")
    ap.add_argument("--to", dest="date_to", help="结束日期 YYYY-MM-DD")
    ap.add_argument("--date", help="单日筛选 YYYY-MM-DD")
    ap.add_argument("--role", help="限定发言角色（例如 我 / 她）")
    ap.add_argument("--id", dest="msg_id", type=int, help="按原始消息 #id 精确查")
    ap.add_argument("--context", type=int, default=0, help="展开命中消息前后 N 条上下文")
    ap.add_argument("--limit", type=int, default=10, help="最多返回命中条数（默认 10）")
    ap.add_argument("--full", action="store_true", help="输出完整正文（默认截断至 260 字）")
    args = ap.parse_args()

    db_path = Path(args.db).resolve() if args.db else resolve_default_db()
    q = " ".join(args.query).strip() or None
    d_from = args.date or args.date_from
    d_to = args.date or args.date_to

    conn = sqlite3.connect(db_path)
    rows = query_messages(conn, q, d_from, d_to, args.role, args.msg_id, args.limit)
    print(f"命中 {len(rows)} 条（query={q!r}, date={d_from}..{d_to}, role={args.role}, id={args.msg_id}）")
    for seq, mid, rnd, role, ts, sl, content, att in rows:
        print("=" * 68)
        if args.context > 0:
            for c_seq, c_mid, c_rnd, c_role, c_ts, c_sl, c_txt, c_att in fetch_context(conn, seq, args.context):
                mark = ">>>" if c_seq == seq else "   "
                snippet = c_txt if args.full else (c_txt[:260] + ("…" if len(c_txt) > 260 else ""))
                att_s = f" 〔附图×{c_att}〕" if c_att else ""
                print(f"{mark} [{c_ts}] 轮{c_rnd} #{c_mid} (切片{c_sl:02d}) {c_role}{att_s}:")
                print(snippet)
        else:
            snippet = content if args.full else (content[:260] + ("…" if len(content) > 260 else ""))
            att_s = f" 〔附图×{att}〕" if att else ""
            print(f"[{ts}] 轮{rnd} #{mid} (切片{sl:02d}) {role}{att_s}:")
            print(snippet)
    conn.close()


if __name__ == "__main__":
    main()
