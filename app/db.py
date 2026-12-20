"""SQLite storage for users, chat sessions, and messages."""

import os
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(os.getenv("DATABASE_PATH", "chatbot.db"))


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with connect() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS sessions (
                id TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                title TEXT NOT NULL DEFAULT 'New chat',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
                role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
                content TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_sessions_user
                ON sessions(user_id, updated_at DESC);
            CREATE INDEX IF NOT EXISTS idx_messages_session
                ON messages(session_id, id);
            """
        )


def create_user(name: str, email: str, password_hash: str) -> dict:
    with connect() as conn:
        cursor = conn.execute(
            "INSERT INTO users (name, email, password_hash, created_at) VALUES (?, ?, ?, ?)",
            (name, email, password_hash, now_iso()),
        )
        user_id = cursor.lastrowid
    return {"id": user_id, "name": name, "email": email}


def get_user_by_email(email: str) -> dict | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    return dict(row) if row else None


def get_user_by_id(user_id: int) -> dict | None:
    with connect() as conn:
        row = conn.execute(
            "SELECT id, name, email, created_at FROM users WHERE id = ?", (user_id,)
        ).fetchone()
    return dict(row) if row else None


def create_session(user_id: int, title: str = "New chat") -> dict:
    session = {
        "id": str(uuid.uuid4()),
        "user_id": user_id,
        "title": title,
        "created_at": now_iso(),
        "updated_at": now_iso(),
    }
    with connect() as conn:
        conn.execute(
            "INSERT INTO sessions (id, user_id, title, created_at, updated_at) "
            "VALUES (:id, :user_id, :title, :created_at, :updated_at)",
            session,
        )
    return session


def list_sessions(user_id: int) -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT id, title, created_at, updated_at FROM sessions "
            "WHERE user_id = ? ORDER BY updated_at DESC",
            (user_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def get_owned_session(session_id: str, user_id: int) -> dict | None:
    """Ownership check: a user can only ever touch their own sessions."""
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM sessions WHERE id = ? AND user_id = ?",
            (session_id, user_id),
        ).fetchone()
    return dict(row) if row else None


def rename_session(session_id: str, user_id: int, title: str) -> bool:
    with connect() as conn:
        cursor = conn.execute(
            "UPDATE sessions SET title = ?, updated_at = ? WHERE id = ? AND user_id = ?",
            (title, now_iso(), session_id, user_id),
        )
    return cursor.rowcount > 0


def delete_session(session_id: str, user_id: int) -> bool:
    with connect() as conn:
        cursor = conn.execute(
            "DELETE FROM sessions WHERE id = ? AND user_id = ?",
            (session_id, user_id),
        )
    return cursor.rowcount > 0


def add_message(session_id: str, role: str, content: str) -> dict:
    message = {
        "session_id": session_id,
        "role": role,
        "content": content,
        "created_at": now_iso(),
    }
    with connect() as conn:
        cursor = conn.execute(
            "INSERT INTO messages (session_id, role, content, created_at) "
            "VALUES (:session_id, :role, :content, :created_at)",
            message,
        )
        message["id"] = cursor.lastrowid
        conn.execute(
            "UPDATE sessions SET updated_at = ? WHERE id = ?",
            (now_iso(), session_id),
        )
    return message


def list_messages(session_id: str, limit: int | None = None) -> list[dict]:
    query = (
        "SELECT id, role, content, created_at FROM messages "
        "WHERE session_id = ? ORDER BY id"
    )
    params: tuple = (session_id,)
    if limit:
        query = (
            "SELECT * FROM (SELECT id, role, content, created_at FROM messages "
            "WHERE session_id = ? ORDER BY id DESC LIMIT ?) ORDER BY id"
        )
        params = (session_id, limit)
    with connect() as conn:
        rows = conn.execute(query, params).fetchall()
    return [dict(row) for row in rows]
