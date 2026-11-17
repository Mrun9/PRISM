"""Interactive CLI inspection tool for PRISM's Held-In Analog Evidence Pool.

Usage:
    python scripts/inspect_evidence_pool.py --summary
    python scripts/inspect_evidence_pool.py --search "battery drain"
    python scripts/inspect_evidence_pool.py --domain CONNECTED_HARDWARE_IOT --limit 5
    python scripts/inspect_evidence_pool.py --id catalog_355d5e2cd09cbe15706cb0fd
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = _REPO_ROOT / "data" / "prism_evidence.db"


def get_connection(db_path: Path = DB_PATH) -> sqlite3.Connection:
    if not db_path.exists():
        print(f"Error: Evidence database not found at {db_path}", file=sys.stderr)
        sys.exit(1)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def print_summary(conn: sqlite3.Connection) -> None:
    cur = conn.cursor()
    total = cur.execute("SELECT COUNT(*) FROM evidence").fetchone()[0]
    fts_count = cur.execute("SELECT COUNT(*) FROM evidence_fts").fetchone()[0]
    verified = cur.execute("SELECT COUNT(*) FROM evidence WHERE verified = 1").fetchone()[0]

    print("=" * 72)
    print(" PRISM HELD-IN ANALOG EVIDENCE POOL SUMMARY")
    print(f" Location: {DB_PATH}")
    print(f" Total Empirical Failure Records: {total:,}")
    print(f" FTS5 Full-Text Indexed Records:  {fts_count:,}")
    print(f" Item-Level Source-Verified:      {verified:,}")
    print("=" * 72)

    print("\n[Breakdown by Domain]")
    domains = cur.execute(
        "SELECT domain, COUNT(*) as cnt FROM evidence GROUP BY domain ORDER BY cnt DESC"
    ).fetchall()
    for row in domains:
        pct = (row["cnt"] / total) * 100 if total else 0.0
        print(f"  * {row['domain']:<36} : {row['cnt']:>5,} ({pct:>5.1f}%)")

    print("\n[Breakdown by Source Type]")
    sources = cur.execute(
        "SELECT source_type, COUNT(*) as cnt FROM evidence GROUP BY source_type ORDER BY cnt DESC"
    ).fetchall()
    for row in sources:
        pct = (row["cnt"] / total) * 100 if total else 0.0
        print(f"  * {row['source_type']:<26} : {row['cnt']:>5,} ({pct:>5.1f}%)")
    print("=" * 72)


def print_record(row: sqlite3.Row, verbose: bool = False) -> None:
    print("-" * 72)
    print(f"ID:          {row['id']}")
    print(f"Domain:      {row['domain']}")
    print(f"Source Type: {row['source_type']}")
    print(f"Title:       {row['title_or_context']}")
    print(f"URL:         {row['source_reference']}")
    print(f"Direction:   {row['direction']} (Score: {row['relevance_score']})")
    content = row["content"].strip()
    if verbose or len(content) <= 300:
        print(f"Content:\n{content}")
    else:
        print(f"Content Excerpt:\n{content[:300]}...")
    print("-" * 72)


def search_records(
    conn: sqlite3.Connection,
    query: str,
    domain: str | None = None,
    limit: int = 5,
    verbose: bool = False,
) -> None:
    cur = conn.cursor()
    print(f"\nSearching for '{query}'" + (f" in domain '{domain}'" if domain else "") + "...\n")
    try:
        # Try FTS5 MATCH first
        if domain:
            sql = """
                SELECT e.* FROM evidence e
                JOIN evidence_fts f ON e.id = f.id
                WHERE evidence_fts MATCH ? AND e.domain = ?
                LIMIT ?
            """
            rows = cur.execute(sql, (query, domain, limit)).fetchall()
        else:
            sql = """
                SELECT e.* FROM evidence e
                JOIN evidence_fts f ON e.id = f.id
                WHERE evidence_fts MATCH ?
                LIMIT ?
            """
            rows = cur.execute(sql, (query, limit)).fetchall()
    except sqlite3.OperationalError:
        # Fallback to LIKE if query syntax fails FTS parsing
        like_pattern = f"%{query}%"
        if domain:
            sql = """
                SELECT * FROM evidence
                WHERE (content LIKE ? OR title_or_context LIKE ?) AND domain = ?
                LIMIT ?
            """
            rows = cur.execute(sql, (like_pattern, like_pattern, domain, limit)).fetchall()
        else:
            sql = """
                SELECT * FROM evidence
                WHERE content LIKE ? OR title_or_context LIKE ?
                LIMIT ?
            """
            rows = cur.execute(sql, (like_pattern, like_pattern, limit)).fetchall()

    if not rows:
        print("No matching failure records found.")
        return

    print(f"Found {len(rows)} matching record(s) (displaying up to {limit}):\n")
    for row in rows:
        print_record(row, verbose=verbose)


def sample_records(
    conn: sqlite3.Connection,
    domain: str | None = None,
    limit: int = 5,
    verbose: bool = False,
) -> None:
    cur = conn.cursor()
    if domain:
        rows = cur.execute(
            "SELECT * FROM evidence WHERE domain = ? ORDER BY RANDOM() LIMIT ?",
            (domain, limit),
        ).fetchall()
    else:
        rows = cur.execute(
            "SELECT * FROM evidence ORDER BY RANDOM() LIMIT ?",
            (limit,),
        ).fetchall()

    print(
        f"\nDisplaying {len(rows)} sample record(s)" + (f" from {domain}" if domain else "") + ":\n"
    )
    for row in rows:
        print_record(row, verbose=verbose)


def get_single_record(conn: sqlite3.Connection, record_id: str) -> None:
    cur = conn.cursor()
    row = cur.execute("SELECT * FROM evidence WHERE id = ?", (record_id,)).fetchone()
    if not row:
        print(f"No record found with ID '{record_id}'", file=sys.stderr)
        return
    print_record(row, verbose=True)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Inspect PRISM Evidence Pool")
    parser.add_argument("--summary", action="store_true", help="Print pool overview statistics")
    parser.add_argument("--search", type=str, help="Search records by keyword using FTS5")
    parser.add_argument("--domain", type=str, help="Filter search/samples by failure domain")
    parser.add_argument("--sample", type=int, help="Sample N random records")
    parser.add_argument("--id", type=str, help="View full details for a specific record ID")
    parser.add_argument("--limit", type=int, default=5, help="Max records to return (default: 5)")
    parser.add_argument(
        "--verbose", action="store_true", help="Show full content without truncation"
    )
    parser.add_argument("--db-path", type=Path, default=DB_PATH, help="Path to evidence database")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    conn = get_connection(args.db_path)

    try:
        if args.id:
            get_single_record(conn, args.id)
        elif args.search:
            search_records(
                conn,
                query=args.search,
                domain=args.domain,
                limit=args.limit,
                verbose=args.verbose,
            )
        elif args.sample:
            sample_records(
                conn,
                domain=args.domain,
                limit=args.sample,
                verbose=args.verbose,
            )
        else:
            # Default action is summary
            print_summary(conn)
            if args.domain:
                sample_records(conn, domain=args.domain, limit=args.limit, verbose=args.verbose)
    finally:
        conn.close()

    return 0


if __name__ == "__main__":
    sys.exit(main())
