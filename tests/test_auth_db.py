import pytest

from app import db
from app.auth import create_token, decode_token, hash_password, verify_password


@pytest.fixture()
def temp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    db.init_db()
    return db


def test_password_hashing():
    stored = hash_password("secret123")
    assert "secret123" not in stored
    assert verify_password("secret123", stored)
    assert not verify_password("wrong", stored)


def test_token_roundtrip_and_tamper():
    token = create_token(42)
    assert decode_token(token) == 42
    assert decode_token(token + "x") is None
    assert decode_token("not-a-token") is None


def test_sessions_are_owned_and_history_saved(temp_db):
    alice = temp_db.create_user("Alice", "alice@example.com", hash_password("pw123456"))
    bob = temp_db.create_user("Bob", "bob@example.com", hash_password("pw123456"))

    session = temp_db.create_session(alice["id"])
    temp_db.add_message(session["id"], "user", "Hello")
    temp_db.add_message(session["id"], "assistant", "Hi Alice")

    # Bob cannot access Alice's session; Alice can, with history in order.
    assert temp_db.get_owned_session(session["id"], bob["id"]) is None
    assert temp_db.get_owned_session(session["id"], alice["id"]) is not None
    history = temp_db.list_messages(session["id"])
    assert [m["content"] for m in history] == ["Hello", "Hi Alice"]
    assert temp_db.list_sessions(bob["id"]) == []
