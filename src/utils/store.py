"""Persistencia local SQLite — rank tracking, snapshots de auditoria y drift."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator

from src.utils.config import config


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Store:
    """Almacén local sin dependencias externas (sqlite3 de la stdlib)."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        self._path = Path(db_path) if db_path else Path(config.storage.db_path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @property
    def path(self) -> Path:
        return self._path

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self._path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS tracked_keywords (
                    project TEXT NOT NULL,
                    keyword TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY (project, keyword)
                );
                CREATE TABLE IF NOT EXISTS rank_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project TEXT NOT NULL,
                    keyword TEXT NOT NULL,
                    domain TEXT NOT NULL,
                    checked_at TEXT NOT NULL,
                    position INTEGER,
                    url TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_rank_lookup
                    ON rank_snapshots (project, keyword, checked_at);
                CREATE TABLE IF NOT EXISTS audit_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project TEXT NOT NULL,
                    target TEXT NOT NULL,
                    checked_at TEXT NOT NULL,
                    payload TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_audit_lookup
                    ON audit_snapshots (project, target, checked_at);
                """
            )

    # ---- Rank tracking ------------------------------------------------

    def track_keywords(self, project: str, keywords: list[str]) -> list[str]:
        now = _now()
        clean = [k.strip() for k in keywords if isinstance(k, str) and k.strip()]
        with self._connect() as conn:
            conn.executemany(
                "INSERT OR IGNORE INTO tracked_keywords (project, keyword, created_at) "
                "VALUES (?, ?, ?)",
                [(project, kw, now) for kw in clean],
            )
        return self.tracked_keywords(project)

    def tracked_keywords(self, project: str) -> list[str]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT keyword FROM tracked_keywords WHERE project = ? "
                "ORDER BY created_at, keyword",
                (project,),
            ).fetchall()
        return [r["keyword"] for r in rows]

    def save_rank_snapshot(
        self,
        project: str,
        keyword: str,
        domain: str,
        position: int | None,
        url: str | None = None,
        checked_at: str | None = None,
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO rank_snapshots "
                "(project, keyword, domain, checked_at, position, url) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (project, keyword, domain, checked_at or _now(), position, url),
            )

    def rank_history(
        self, project: str, days: int = 30, keyword: str | None = None
    ) -> dict[str, list[dict[str, Any]]]:
        cutoff = (
            datetime.now(timezone.utc) - timedelta(days=days)
        ).isoformat()
        query = (
            "SELECT keyword, checked_at, position, url FROM rank_snapshots "
            "WHERE project = ? AND checked_at >= ?"
        )
        params: list[Any] = [project, cutoff]
        if keyword:
            query += " AND keyword = ?"
            params.append(keyword)
        query += " ORDER BY checked_at ASC"

        history: dict[str, list[dict[str, Any]]] = {}
        with self._connect() as conn:
            for row in conn.execute(query, params).fetchall():
                history.setdefault(row["keyword"], []).append(
                    {
                        "checked_at": row["checked_at"],
                        "position": row["position"],
                        "url": row["url"],
                    }
                )
        return history

    # ---- Auditoria on-page --------------------------------------------

    def save_audit_snapshot(
        self,
        project: str,
        target: str,
        payload: dict[str, Any],
        checked_at: str | None = None,
    ) -> str:
        ts = checked_at or _now()
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO audit_snapshots "
                "(project, target, checked_at, payload) VALUES (?, ?, ?, ?)",
                (project, target, ts, json.dumps(payload, ensure_ascii=False)),
            )
        return ts

    def latest_audit(self, project: str, target: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT checked_at, payload FROM audit_snapshots "
                "WHERE project = ? AND target = ? "
                "ORDER BY checked_at DESC, id DESC LIMIT 1",
                (project, target),
            ).fetchone()
        if row is None:
            return None
        try:
            payload = json.loads(row["payload"])
        except Exception:
            payload = {}
        return {"checked_at": row["checked_at"], "payload": payload}
