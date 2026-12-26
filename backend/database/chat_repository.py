"""PostgreSQL repository for users, conversations, messages, and message_sources."""

from __future__ import annotations

import logging
from typing import Any

import bcrypt
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from backend.vectorstore.postgre_client import get_postgresql

logger = logging.getLogger("chat_repository")


def _serialize_dt(value: Any) -> str | None:
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def register_user(username: str, password: str) -> dict[str, Any]:
    """Create a new user with a bcrypt-hashed password."""
    clean_username = username.strip()
    if len(clean_username) < 3:
        raise ValueError("Tên đăng nhập phải có ít nhất 3 ký tự.")
    if len(password) < 6:
        raise ValueError("Mật khẩu phải có ít nhất 6 ký tự.")

    password_hash = bcrypt.hashpw(
        password.encode("utf-8"), bcrypt.gensalt()
    ).decode("utf-8")

    engine = get_postgresql()
    try:
        with engine.begin() as conn:
            row = conn.execute(
                text(
                    """
                    INSERT INTO users (username, password_hash)
                    VALUES (:username, :password_hash)
                    RETURNING id, username, created_at
                    """
                ),
                {"username": clean_username, "password_hash": password_hash},
            ).mappings().one()
        return {
            "id": int(row["id"]),
            "username": row["username"],
            "created_at": _serialize_dt(row["created_at"]),
        }
    except IntegrityError as exc:
        raise ValueError("Tên đăng nhập đã được sử dụng.") from exc


def authenticate_user(username: str, password: str) -> dict[str, Any] | None:
    """Verify username and password, returning user info if valid."""
    clean_username = username.strip()
    if not clean_username or not password:
        return None

    engine = get_postgresql()
    with engine.connect() as conn:
        row = conn.execute(
            text(
                """
                SELECT id, username, password_hash, created_at
                FROM users
                WHERE username = :username
                """
            ),
            {"username": clean_username},
        ).mappings().first()

    if row is None:
        return None

    stored_hash = row["password_hash"]
    try:
        valid = bcrypt.checkpw(password.encode("utf-8"), stored_hash.encode("utf-8"))
    except ValueError:
        valid = False

    if not valid:
        return None

    return {
        "id": int(row["id"]),
        "username": row["username"],
        "created_at": _serialize_dt(row["created_at"]),
    }


def get_user_by_id(user_id: int) -> dict[str, Any] | None:
    """Fetch a user by primary key."""
    engine = get_postgresql()
    with engine.connect() as conn:
        row = conn.execute(
            text("SELECT id, username, created_at FROM users WHERE id = :user_id"),
            {"user_id": user_id},
        ).mappings().first()
    if row is None:
        return None
    return {
        "id": int(row["id"]),
        "username": row["username"],
        "created_at": _serialize_dt(row["created_at"]),
    }


def create_conversation(user_id: int, title: str | None = None) -> dict[str, Any]:
    """Create a new conversation belonging to user_id."""
    clean_title = (title or "Cuộc trò chuyện mới").strip()[:120]
    engine = get_postgresql()
    with engine.begin() as conn:
        row = conn.execute(
            text(
                """
                INSERT INTO conversations (user_id, title)
                VALUES (:user_id, :title)
                RETURNING id, user_id, title, created_at, updated_at
                """
            ),
            {"user_id": user_id, "title": clean_title},
        ).mappings().one()
    return {
        "id": int(row["id"]),
        "user_id": int(row["user_id"]),
        "title": row["title"],
        "created_at": _serialize_dt(row["created_at"]),
        "updated_at": _serialize_dt(row["updated_at"]),
    }


def list_conversations(user_id: int) -> list[dict[str, Any]]:
    """List all conversations for a user, most recently updated first."""
    engine = get_postgresql()
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                """
                SELECT
                    c.id,
                    c.user_id,
                    c.title,
                    c.created_at,
                    c.updated_at,
                    (
                        SELECT COUNT(*)
                        FROM messages m
                        WHERE m.conversation_id = c.id
                    ) AS message_count
                FROM conversations c
                WHERE c.user_id = :user_id
                ORDER BY c.updated_at DESC, c.id DESC
                """
            ),
            {"user_id": user_id},
        ).mappings().all()

    return [
        {
            "id": int(row["id"]),
            "user_id": int(row["user_id"]),
            "title": row["title"] or "Cuộc trò chuyện mới",
            "message_count": int(row["message_count"]),
            "created_at": _serialize_dt(row["created_at"]),
            "updated_at": _serialize_dt(row["updated_at"]),
        }
        for row in rows
    ]


def get_conversation(conversation_id: int, user_id: int) -> dict[str, Any] | None:
    """Get a conversation if owned by user_id."""
    engine = get_postgresql()
    with engine.connect() as conn:
        row = conn.execute(
            text(
                """
                SELECT id, user_id, title, created_at, updated_at
                FROM conversations
                WHERE id = :conversation_id AND user_id = :user_id
                """
            ),
            {"conversation_id": conversation_id, "user_id": user_id},
        ).mappings().first()
    if row is None:
        return None
    return {
        "id": int(row["id"]),
        "user_id": int(row["user_id"]),
        "title": row["title"] or "Cuộc trò chuyện mới",
        "created_at": _serialize_dt(row["created_at"]),
        "updated_at": _serialize_dt(row["updated_at"]),
    }


def update_conversation_title(
    conversation_id: int, user_id: int, title: str
) -> dict[str, Any] | None:
    """Rename a conversation owned by user_id."""
    clean_title = title.strip()[:120]
    if not clean_title:
        raise ValueError("Tiêu đề cuộc trò chuyện không được để trống.")

    engine = get_postgresql()
    with engine.begin() as conn:
        row = conn.execute(
            text(
                """
                UPDATE conversations
                SET title = :title, updated_at = now()
                WHERE id = :conversation_id AND user_id = :user_id
                RETURNING id, user_id, title, created_at, updated_at
                """
            ),
            {
                "conversation_id": conversation_id,
                "user_id": user_id,
                "title": clean_title,
            },
        ).mappings().first()
    if row is None:
        return None
    return {
        "id": int(row["id"]),
        "user_id": int(row["user_id"]),
        "title": row["title"],
        "created_at": _serialize_dt(row["created_at"]),
        "updated_at": _serialize_dt(row["updated_at"]),
    }


def delete_conversation(conversation_id: int, user_id: int) -> bool:
    """Delete a conversation owned by user_id (cascades to messages & sources)."""
    engine = get_postgresql()
    with engine.begin() as conn:
        result = conn.execute(
            text(
                """
                DELETE FROM conversations
                WHERE id = :conversation_id AND user_id = :user_id
                """
            ),
            {"conversation_id": conversation_id, "user_id": user_id},
        )
    return result.rowcount > 0


def save_user_message(
    conversation_id: int, content: str, auto_title: str | None = None
) -> dict[str, Any]:
    """Insert a user message and bump conversation updated_at (and title if provided)."""
    engine = get_postgresql()
    with engine.begin() as conn:
        msg_row = conn.execute(
            text(
                """
                INSERT INTO messages (conversation_id, role, content)
                VALUES (:conversation_id, 'user', :content)
                RETURNING id, conversation_id, role, content, created_at
                """
            ),
            {"conversation_id": conversation_id, "content": content},
        ).mappings().one()

        if auto_title:
            conn.execute(
                text(
                    """
                    UPDATE conversations
                    SET title = :title, updated_at = now()
                    WHERE id = :conversation_id
                    """
                ),
                {"conversation_id": conversation_id, "title": auto_title[:120]},
            )
        else:
            conn.execute(
                text(
                    """
                    UPDATE conversations
                    SET updated_at = now()
                    WHERE id = :conversation_id
                    """
                ),
                {"conversation_id": conversation_id},
            )

    return {
        "id": int(msg_row["id"]),
        "conversation_id": int(msg_row["conversation_id"]),
        "role": msg_row["role"],
        "content": msg_row["content"],
        "created_at": _serialize_dt(msg_row["created_at"]),
        "sources": [],
    }


def save_assistant_message_with_sources(
    conversation_id: int,
    content: str,
    sources: list[dict[str, Any]],
) -> dict[str, Any]:
    """Insert an assistant message and link retrieved chunks in message_sources."""
    engine = get_postgresql()
    with engine.begin() as conn:
        msg_row = conn.execute(
            text(
                """
                INSERT INTO messages (conversation_id, role, content)
                VALUES (:conversation_id, 'assistant', :content)
                RETURNING id, conversation_id, role, content, created_at
                """
            ),
            {"conversation_id": conversation_id, "content": content},
        ).mappings().one()

        message_id = int(msg_row["id"])

        seen_chunks: set[int] = set()
        for src in sources:
            chunk_id = src.get("chunk_id")
            if chunk_id is None:
                continue
            chunk_id_int = int(chunk_id)
            if chunk_id_int in seen_chunks:
                continue
            seen_chunks.add(chunk_id_int)

            conn.execute(
                text(
                    """
                    INSERT INTO message_sources (message_id, chunk_id, rank, score)
                    VALUES (:message_id, :chunk_id, :rank, :score)
                    ON CONFLICT (message_id, chunk_id) DO NOTHING
                    """
                ),
                {
                    "message_id": message_id,
                    "chunk_id": chunk_id_int,
                    "rank": int(src.get("rank", 1)),
                    "score": float(src["score"]) if src.get("score") is not None else None,
                },
            )

        conn.execute(
            text(
                """
                UPDATE conversations
                SET updated_at = now()
                WHERE id = :conversation_id
                """
            ),
            {"conversation_id": conversation_id},
        )

    return {
        "id": message_id,
        "conversation_id": int(msg_row["conversation_id"]),
        "role": msg_row["role"],
        "content": msg_row["content"],
        "created_at": _serialize_dt(msg_row["created_at"]),
        "sources": sources,
    }


def get_messages_with_sources(
    conversation_id: int, user_id: int
) -> list[dict[str, Any]] | None:
    """Fetch all messages in a conversation with their cited sources."""
    conv = get_conversation(conversation_id, user_id)
    if conv is None:
        return None

    engine = get_postgresql()
    with engine.connect() as conn:
        msg_rows = conn.execute(
            text(
                """
                SELECT id, conversation_id, role, content, created_at
                FROM messages
                WHERE conversation_id = :conversation_id
                ORDER BY created_at ASC, id ASC
                """
            ),
            {"conversation_id": conversation_id},
        ).mappings().all()

        source_rows = conn.execute(
            text(
                """
                SELECT
                    ms.message_id,
                    ms.chunk_id,
                    ms.rank,
                    ms.score,
                    c.chunk_index,
                    c.content AS chunk_content,
                    c.metadata AS chunk_metadata,
                    d.document_code,
                    d.document_type,
                    d.document_number,
                    d.title AS document_title,
                    d.source_url
                FROM message_sources ms
                JOIN messages m ON m.id = ms.message_id
                JOIN chunks c ON c.id = ms.chunk_id
                LEFT JOIN documents d ON d.id = c.document_id
                WHERE m.conversation_id = :conversation_id
                ORDER BY ms.message_id ASC, ms.rank ASC
                """
            ),
            {"conversation_id": conversation_id},
        ).mappings().all()

    sources_by_msg: dict[int, list[dict[str, Any]]] = {}
    for row in source_rows:
        msg_id = int(row["message_id"])
        meta = row["chunk_metadata"] if isinstance(row["chunk_metadata"], dict) else {}
        sources_by_msg.setdefault(msg_id, []).append(
            {
                "chunk_id": int(row["chunk_id"]),
                "rank": int(row["rank"]),
                "score": float(row["score"]) if row["score"] is not None else None,
                "chunk_index": int(row["chunk_index"]),
                "document_code": row["document_code"],
                "document_type": row["document_type"],
                "document_number": row["document_number"],
                "document_title": row["document_title"] or meta.get("title"),
                "source_url": row["source_url"],
                "content": row["chunk_content"],
                "metadata": meta,
            }
        )

    return [
        {
            "id": int(m["id"]),
            "conversation_id": int(m["conversation_id"]),
            "role": m["role"],
            "content": m["content"],
            "created_at": _serialize_dt(m["created_at"]),
            "sources": sources_by_msg.get(int(m["id"]), []),
        }
        for m in msg_rows
    ]


def get_recent_messages(
    conversation_id: int, limit: int = 6, exclude_message_id: int | None = None
) -> list[dict[str, str]]:
    """Fetch the most recent messages for a conversation in chronological order."""
    if limit <= 0:
        return []
    engine = get_postgresql()
    with engine.connect() as conn:
        if exclude_message_id is not None:
            rows = conn.execute(
                text(
                    """
                    SELECT role, content
                    FROM (
                        SELECT id, role, content, created_at
                        FROM messages
                        WHERE conversation_id = :conversation_id
                          AND id <> :exclude_message_id
                        ORDER BY created_at DESC, id DESC
                        LIMIT :limit
                    ) sub
                    ORDER BY created_at ASC, id ASC
                    """
                ),
                {
                    "conversation_id": conversation_id,
                    "exclude_message_id": exclude_message_id,
                    "limit": limit,
                },
            ).mappings().all()
        else:
            rows = conn.execute(
                text(
                    """
                    SELECT role, content
                    FROM (
                        SELECT id, role, content, created_at
                        FROM messages
                        WHERE conversation_id = :conversation_id
                        ORDER BY created_at DESC, id DESC
                        LIMIT :limit
                    ) sub
                    ORDER BY created_at ASC, id ASC
                    """
                ),
                {"conversation_id": conversation_id, "limit": limit},
            ).mappings().all()

    return [{"role": str(r["role"]), "content": str(r["content"])} for r in rows]
