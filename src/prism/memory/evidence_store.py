"""Evidence Memory Store using SQLite and Full-Text Search (FTS5)."""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from threading import RLock
from typing import Self

import anyio

from prism.contracts.evidence import EvidenceDirection, EvidenceItem, EvidenceSourceType


class EvidenceStore:
    """Thread-safe storage and retrieval of empirical human evidence using SQLite and FTS5."""

    def __init__(self, db_path: str | Path = ":memory:") -> None:
        self.db_path = str(db_path)
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)

        self._lock = RLock()
        self._conn = sqlite3.connect(
            self.db_path,
            check_same_thread=False,
            timeout=10.0,
        )
        self._conn.row_factory = sqlite3.Row
        self._init_db()

    def _init_db(self) -> None:
        with self._lock, self._conn as conn:
            conn.execute("PRAGMA busy_timeout = 10000")
            if self.db_path != ":memory:":
                conn.execute("PRAGMA journal_mode = WAL")

            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS evidence (
                    id TEXT PRIMARY KEY,
                    source_type TEXT NOT NULL,
                    source_reference TEXT NOT NULL,
                    title_or_context TEXT NOT NULL,
                    content TEXT NOT NULL,
                    domain TEXT NOT NULL DEFAULT '',
                    taxonomy_category TEXT NOT NULL DEFAULT '',
                    verified INTEGER NOT NULL DEFAULT 0,
                    relevance_score REAL NOT NULL,
                    direction TEXT NOT NULL DEFAULT 'SUPPORTS_VULNERABILITY',
                    source_fingerprint TEXT NOT NULL DEFAULT '',
                    harvested_at TEXT NOT NULL
                )
                """
            )

            # Schema evolution: upgrade existing tables created under earlier schemas
            cursor = conn.execute("PRAGMA table_info(evidence)")
            existing_columns = {row["name"] for row in cursor.fetchall()}
            if "direction" not in existing_columns:
                conn.execute(
                    "ALTER TABLE evidence ADD COLUMN direction TEXT NOT NULL DEFAULT 'SUPPORTS_VULNERABILITY'"
                )
            if "source_fingerprint" not in existing_columns:
                conn.execute(
                    "ALTER TABLE evidence ADD COLUMN source_fingerprint TEXT NOT NULL DEFAULT ''"
                )
            for column, definition in (
                ("domain", "TEXT NOT NULL DEFAULT ''"),
                ("taxonomy_category", "TEXT NOT NULL DEFAULT ''"),
                ("verified", "INTEGER NOT NULL DEFAULT 0"),
            ):
                if column not in existing_columns:
                    conn.execute(f"ALTER TABLE evidence ADD COLUMN {column} {definition}")
            try:
                conn.execute(
                    """
                    CREATE VIRTUAL TABLE IF NOT EXISTS evidence_fts USING fts5(
                        id UNINDEXED,
                        title_or_context,
                        content,
                        tokenize = 'porter ascii'
                    )
                    """
                )
                self._has_fts = True
                # Backfill any legacy or unindexed evidence rows into FTS index
                conn.execute(
                    """
                    INSERT INTO evidence_fts (id, title_or_context, content)
                    SELECT id, title_or_context, content FROM evidence
                    WHERE id NOT IN (SELECT id FROM evidence_fts)
                    """
                )
            except sqlite3.OperationalError:
                self._has_fts = False

    def add_item(self, item: EvidenceItem) -> None:
        """Insert or replace an evidence item."""
        self.add_items([item])

    def add_items(self, items: Sequence[EvidenceItem]) -> None:
        """Batch insert or replace evidence items atomically."""
        if not items:
            return

        with self._lock, self._conn as conn:
            for item in items:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO evidence (
                        id, source_type, source_reference, title_or_context,
                        content, domain, taxonomy_category, verified,
                        relevance_score, direction, source_fingerprint, harvested_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        item.id,
                        item.source_type.value,
                        item.source_reference,
                        item.title_or_context,
                        item.content,
                        item.domain,
                        item.taxonomy_category,
                        int(item.verified),
                        item.relevance_score,
                        item.direction.value,
                        item.source_fingerprint,
                        item.harvested_at.isoformat(),
                    ),
                )
                if self._has_fts:
                    conn.execute("DELETE FROM evidence_fts WHERE id = ?", (item.id,))
                    conn.execute(
                        """
                        INSERT INTO evidence_fts (id, title_or_context, content)
                        VALUES (?, ?, ?)
                        """,
                        (item.id, item.title_or_context, item.content),
                    )

    async def add_items_async(self, items: Sequence[EvidenceItem]) -> None:
        """Asynchronously insert evidence items via worker thread."""
        await anyio.to_thread.run_sync(self.add_items, items)

    def get_item(self, item_id: str) -> EvidenceItem | None:
        """Retrieve an evidence item by its unique ID."""
        with self._lock:
            cursor = self._conn.execute("SELECT * FROM evidence WHERE id = ?", (item_id,))
            row = cursor.fetchone()
            if not row:
                return None
            return self._row_to_item(row)

    def search(
        self,
        query: str = "",
        source_type: EvidenceSourceType | None = None,
        min_relevance: float = 0.0,
        limit: int = 10,
        match_all: bool = False,
    ) -> list[EvidenceItem]:
        """Search evidence with input sanitization, bounds checking, and FTS ranking."""
        if not 0.0 <= min_relevance <= 1.0:
            raise ValueError(f"min_relevance must be between 0.0 and 1.0, got {min_relevance}")
        safe_limit = max(1, min(limit, 100))

        with self._lock:
            params: list[object] = []
            conditions: list[str] = ["e.relevance_score >= ?"]
            params.append(min_relevance)

            if source_type:
                conditions.append("e.source_type = ?")
                params.append(source_type.value)

            where_clause = " AND ".join(conditions)

            if query and self._has_fts:
                clean_terms = "".join(
                    c if c.isalnum() or c.isspace() else " " for c in query
                ).strip()
                if clean_terms:
                    joiner = " AND " if match_all else " OR "
                    fts_query = joiner.join(f'"{term}"*' for term in clean_terms.split())
                    sql = f"""
                        SELECT e.* FROM evidence e
                        JOIN evidence_fts f ON e.id = f.id
                        WHERE evidence_fts MATCH ? AND {where_clause}
                        ORDER BY bm25(evidence_fts), e.relevance_score DESC
                        LIMIT ?
                    """
                    try:
                        cursor = self._conn.execute(sql, [fts_query, *params, safe_limit])
                        return [self._row_to_item(row) for row in cursor.fetchall()]
                    except sqlite3.OperationalError:
                        pass

            # Fallback SQL search with escaped LIKE wildcards
            if query:
                escaped_query = query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
                like_term = f"%{escaped_query}%"
                where_clause += (
                    " AND (e.title_or_context LIKE ? ESCAPE '\\' OR e.content LIKE ? ESCAPE '\\')"
                )
                params.extend([like_term, like_term])

            sql = f"""
                SELECT e.* FROM evidence e
                WHERE {where_clause}
                ORDER BY e.relevance_score DESC
                LIMIT ?
            """
            cursor = self._conn.execute(sql, [*params, safe_limit])
            return [self._row_to_item(row) for row in cursor.fetchall()]

    async def search_async(
        self,
        query: str = "",
        source_type: EvidenceSourceType | None = None,
        min_relevance: float = 0.0,
        limit: int = 10,
    ) -> list[EvidenceItem]:
        """Asynchronously search evidence via worker thread."""
        return await anyio.to_thread.run_sync(
            lambda: self.search(
                query=query, source_type=source_type, min_relevance=min_relevance, limit=limit
            )
        )

    def list_all(self) -> list[EvidenceItem]:
        """List all evidence items sorted by harvested date descending."""
        with self._lock:
            cursor = self._conn.execute("SELECT * FROM evidence ORDER BY harvested_at DESC")
            return [self._row_to_item(row) for row in cursor.fetchall()]

    def count(self) -> int:
        """Count total stored evidence records."""
        with self._lock:
            cursor = self._conn.execute("SELECT COUNT(*) FROM evidence")
            return int(cursor.fetchone()[0])

    def verified_source_ids(self) -> set[str]:
        """Return IDs with explicitly verified HTTPS source references."""
        with self._lock:
            cursor = self._conn.execute(
                "SELECT id FROM evidence WHERE verified = 1 AND source_reference LIKE 'https://%'"
            )
            return {str(row[0]) for row in cursor.fetchall()}

    def snapshot(self) -> EvidenceStore:
        """Copy this store to memory using SQLite backup, including its FTS index."""
        copy = EvidenceStore(":memory:")
        try:
            with self._lock, copy._lock:
                self._conn.backup(copy._conn)
                copy._has_fts = self._has_fts
            return copy
        except BaseException:
            copy.close()
            raise

    def clear(self) -> None:
        """Empty the evidence store atomically."""
        with self._lock, self._conn as conn:
            conn.execute("DELETE FROM evidence")
            if self._has_fts:
                conn.execute("DELETE FROM evidence_fts")

    def close(self) -> None:
        """Close database connection."""
        with self._lock:
            if hasattr(self, "_conn") and self._conn:
                self._conn.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, exc_type: object, exc_val: object, exc_tb: object) -> None:
        self.close()

    @staticmethod
    def _row_to_item(row: sqlite3.Row) -> EvidenceItem:
        row_keys = set(row.keys())
        direction_val = row["direction"] if "direction" in row_keys else "SUPPORTS_VULNERABILITY"
        fingerprint_val = row["source_fingerprint"] if "source_fingerprint" in row_keys else ""

        return EvidenceItem(
            id=row["id"],
            source_type=EvidenceSourceType(row["source_type"]),
            source_reference=row["source_reference"],
            title_or_context=row["title_or_context"],
            content=row["content"],
            domain=row["domain"] if "domain" in row_keys else "",
            taxonomy_category=row["taxonomy_category"] if "taxonomy_category" in row_keys else "",
            verified=bool(row["verified"]) if "verified" in row_keys else False,
            relevance_score=float(row["relevance_score"]),
            direction=EvidenceDirection(direction_val),
            source_fingerprint=fingerprint_val,
            harvested_at=datetime.fromisoformat(row["harvested_at"]),
        )
