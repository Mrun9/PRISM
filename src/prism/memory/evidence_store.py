"""Evidence Memory Store using SQLite and Full-Text Search (FTS5)."""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import Self

from prism.contracts.evidence import EvidenceItem, EvidenceSourceType


class EvidenceStore:
    """Stores and retrieves empirical human evidence, reviews, and analog failure cases."""

    def __init__(self, db_path: str | Path = ":memory:") -> None:
        self.db_path = str(db_path)
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.db_path)
        self._conn.row_factory = sqlite3.Row
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        return self._conn

    def _init_db(self) -> None:
        with self._get_connection() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS evidence (
                    id TEXT PRIMARY KEY,
                    source_type TEXT NOT NULL,
                    source_reference TEXT NOT NULL,
                    title_or_context TEXT NOT NULL,
                    content TEXT NOT NULL,
                    relevance_score REAL NOT NULL,
                    harvested_at TEXT NOT NULL
                )
                """
            )
            # Create FTS5 virtual table for keyword and semantic search if available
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
            except sqlite3.OperationalError:
                self._has_fts = False

    def add_item(self, item: EvidenceItem) -> None:
        """Insert or replace an evidence item."""
        self.add_items([item])

    def add_items(self, items: Sequence[EvidenceItem]) -> None:
        """Batch insert or replace evidence items."""
        if not items:
            return

        with self._get_connection() as conn:
            for item in items:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO evidence (
                        id, source_type, source_reference, title_or_context,
                        content, relevance_score, harvested_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        item.id,
                        item.source_type.value,
                        item.source_reference,
                        item.title_or_context,
                        item.content,
                        item.relevance_score,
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

    def get_item(self, item_id: str) -> EvidenceItem | None:
        """Retrieve an evidence item by its unique ID."""
        with self._get_connection() as conn:
            cursor = conn.execute("SELECT * FROM evidence WHERE id = ?", (item_id,))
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
    ) -> list[EvidenceItem]:
        """Search evidence by keyword/FTS and optional filters."""
        with self._get_connection() as conn:
            params: list[object] = []
            conditions: list[str] = ["relevance_score >= ?"]
            params.append(min_relevance)

            if source_type:
                conditions.append("source_type = ?")
                params.append(source_type.value)

            where_clause = " AND ".join(conditions)

            if query and self._has_fts:
                # Sanitize FTS5 query terms (keep alphanumeric and spaces)
                clean_terms = "".join(c if c.isalnum() or c.isspace() else " " for c in query).strip()
                if clean_terms:
                    fts_query = " OR ".join(f'"{term}"*' for term in clean_terms.split())
                    sql = f"""
                        SELECT e.* FROM evidence e
                        JOIN evidence_fts f ON e.id = f.id
                        WHERE evidence_fts MATCH ? AND {where_clause}
                        ORDER BY bm25(evidence_fts), e.relevance_score DESC
                        LIMIT ?
                    """
                    try:
                        cursor = conn.execute(sql, [fts_query, *params, limit])
                        return [self._row_to_item(row) for row in cursor.fetchall()]
                    except sqlite3.OperationalError:
                        pass  # Fall back to standard query

            # Fallback SQL LIKE search or non-query filter
            if query:
                like_term = f"%{query}%"
                where_clause += " AND (title_or_context LIKE ? OR content LIKE ?)"
                params.extend([like_term, like_term])

            sql = f"""
                SELECT * FROM evidence
                WHERE {where_clause}
                ORDER BY relevance_score DESC
                LIMIT ?
            """
            cursor = conn.execute(sql, [*params, limit])
            return [self._row_to_item(row) for row in cursor.fetchall()]

    def list_all(self) -> list[EvidenceItem]:
        """List all evidence items sorted by harvested date descending."""
        with self._get_connection() as conn:
            cursor = conn.execute("SELECT * FROM evidence ORDER BY harvested_at DESC")
            return [self._row_to_item(row) for row in cursor.fetchall()]

    def count(self) -> int:
        """Count total stored evidence records."""
        with self._get_connection() as conn:
            cursor = conn.execute("SELECT COUNT(*) FROM evidence")
            return int(cursor.fetchone()[0])

    def clear(self) -> None:
        """Empty the evidence store."""
        with self._get_connection() as conn:
            conn.execute("DELETE FROM evidence")
            if self._has_fts:
                conn.execute("DELETE FROM evidence_fts")

    def close(self) -> None:
        """Close database connection."""
        if hasattr(self, "_conn") and self._conn:
            self._conn.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()

    @staticmethod
    def _row_to_item(row: sqlite3.Row) -> EvidenceItem:
        return EvidenceItem(
            id=row["id"],
            source_type=EvidenceSourceType(row["source_type"]),
            source_reference=row["source_reference"],
            title_or_context=row["title_or_context"],
            content=row["content"],
            relevance_score=float(row["relevance_score"]),
            harvested_at=datetime.fromisoformat(row["harvested_at"]),
        )
