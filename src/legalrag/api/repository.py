"""Conversation repository backed by SQLite."""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import UTC, datetime
from typing import Any

from legalrag.api.db import Database


def _now() -> str:
    return datetime.now(UTC).isoformat()


class Repository:
    def __init__(self, database: Database) -> None:
        self.database = database
        self.database.initialize()

    @staticmethod
    def _conversation(row: sqlite3.Row) -> dict[str, Any]:
        return dict(row)

    @staticmethod
    def _message(row: sqlite3.Row) -> dict[str, Any]:
        result = dict(row)
        for field in ("route_json", "sources_json", "trace_json"):
            result[field.removesuffix("_json")] = (
                json.loads(result.pop(field)) if result[field] is not None else None
            )
        return result

    def create_conversation(self, mode: str = "qa") -> dict[str, Any]:
        if mode not in {"qa", "search"}:
            raise ValueError("mode must be qa or search")
        now = _now()
        item = {
            "id": str(uuid.uuid4()),
            "title": "Cuộc trò chuyện mới",
            "mode": mode,
            "message_count": 0,
            "created_at": now,
            "updated_at": now,
        }
        with self.database.connect() as connection:
            connection.execute(
                "INSERT INTO conversations(id,title,mode,created_at,updated_at) VALUES(?,?,?,?,?)",
                (item["id"], item["title"], mode, now, now),
            )
        return item

    def list_conversations(self) -> list[dict[str, Any]]:
        with self.database.connect() as connection:
            rows = connection.execute(
                "SELECT c.id,c.title,c.mode,c.created_at,c.updated_at,COUNT(m.id) AS message_count "
                "FROM conversations c LEFT JOIN messages m ON m.conversation_id=c.id "
                "GROUP BY c.id ORDER BY c.updated_at DESC"
            ).fetchall()
        return [self._conversation(row) for row in rows]

    def get_conversation(self, conversation_id: str) -> dict[str, Any] | None:
        with self.database.connect() as connection:
            row = connection.execute(
                "SELECT id,title,mode,created_at,updated_at FROM conversations WHERE id=?",
                (conversation_id,),
            ).fetchone()
            if row is None:
                return None
            messages = connection.execute(
                "SELECT * FROM messages WHERE conversation_id=? ORDER BY seq",
                (conversation_id,),
            ).fetchall()
        item = self._conversation(row)
        item["messages"] = [self._message(message) for message in messages]
        item["message_count"] = len(messages)
        return item

    def rename_conversation(self, conversation_id: str, title: str) -> dict[str, Any] | None:
        with self.database.connect() as connection:
            cursor = connection.execute(
                "UPDATE conversations SET title=?,updated_at=? WHERE id=?",
                (title.strip(), _now(), conversation_id),
            )
            if cursor.rowcount == 0:
                return None
        return next(
            (item for item in self.list_conversations() if item["id"] == conversation_id), None
        )

    def update_mode(self, conversation_id: str, mode: str) -> bool:
        if mode not in {"qa", "search"}:
            raise ValueError("mode must be qa or search")
        with self.database.connect() as connection:
            cursor = connection.execute(
                "UPDATE conversations SET mode=?,updated_at=? WHERE id=?",
                (mode, _now(), conversation_id),
            )
        return cursor.rowcount > 0

    def delete_conversation(self, conversation_id: str) -> bool:
        with self.database.connect() as connection:
            cursor = connection.execute("DELETE FROM conversations WHERE id=?", (conversation_id,))
        return cursor.rowcount > 0

    def add_message(
        self,
        conversation_id: str,
        role: str,
        content: str,
        *,
        route: Any = None,
        sources: Any = None,
        trace: Any = None,
        rejected: bool = False,
        truncated: bool = False,
        message_id: str | None = None,
    ) -> str:
        message_id = message_id or str(uuid.uuid4())
        now = _now()
        with self.database.write_lock, self.database.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT COALESCE(MAX(seq),0)+1 FROM messages WHERE conversation_id=?",
                (conversation_id,),
            ).fetchone()
            seq = int(row[0])
            connection.execute(
                "INSERT INTO messages(id,conversation_id,seq,role,content,route_json,"
                "sources_json,trace_json,rejected,truncated,created_at) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (
                    message_id,
                    conversation_id,
                    seq,
                    role,
                    content,
                    json.dumps(route, ensure_ascii=False) if route is not None else None,
                    json.dumps(sources, ensure_ascii=False) if sources is not None else None,
                    json.dumps(trace, ensure_ascii=False) if trace is not None else None,
                    int(rejected),
                    int(truncated),
                    now,
                ),
            )
            if role == "user" and seq == 1:
                connection.execute(
                    "UPDATE conversations SET title=?,updated_at=? WHERE id=?",
                    (content.strip()[:48], now, conversation_id),
                )
            else:
                connection.execute(
                    "UPDATE conversations SET updated_at=? WHERE id=?",
                    (now, conversation_id),
                )
        return message_id
