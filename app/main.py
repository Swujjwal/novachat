"""Professional chatbot: FastAPI + LangChain + SQLite + JWT auth."""

import json
import re
import sqlite3
from pathlib import Path

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app import db
from app.auth import create_token, decode_token, hash_password, verify_password
from app.llm import build_messages, extract_text, get_chat_model, provider_name

load_dotenv()
db.init_db()

app = FastAPI(title="Professional Chatbot")
STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class RegisterRequest(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    email: str = Field(max_length=200)
    password: str = Field(min_length=6, max_length=200)


class LoginRequest(BaseModel):
    email: str
    password: str


class RenameRequest(BaseModel):
    title: str = Field(min_length=1, max_length=120)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=8000)


def current_user(authorization: str | None = Header(default=None)) -> dict:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Login required.")
    user_id = decode_token(authorization.removeprefix("Bearer ").strip())
    user = db.get_user_by_id(user_id) if user_id else None
    if not user:
        raise HTTPException(status_code=401, detail="Session expired. Login again.")
    return user


def owned_session(session_id: str, user: dict) -> dict:
    session = db.get_owned_session(session_id, user["id"])
    if not session:
        raise HTTPException(status_code=404, detail="Chat session not found.")
    return session


def auth_response(user: dict) -> dict:
    return {
        "token": create_token(user["id"]),
        "user": {"id": user["id"], "name": user["name"], "email": user["email"]},
    }


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "provider": provider_name()}


# ---------- Auth ----------


@app.post("/api/auth/register")
def register(request: RegisterRequest) -> dict:
    email = request.email.strip().lower()
    if not EMAIL_RE.match(email):
        raise HTTPException(status_code=422, detail="Enter a valid email address.")
    try:
        user = db.create_user(request.name.strip(), email, hash_password(request.password))
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="An account with this email already exists.")
    return auth_response(user)


@app.post("/api/auth/login")
def login(request: LoginRequest) -> dict:
    user = db.get_user_by_email(request.email.strip().lower())
    if not user or not verify_password(request.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    return auth_response(user)


@app.get("/api/auth/me")
def me(user: dict = Depends(current_user)) -> dict:
    return {"user": user}


@app.post("/api/auth/logout")
def logout(user: dict = Depends(current_user)) -> dict:
    # JWTs are stateless: the client deletes its token. Short expiry in
    # app/auth.py bounds how long a leaked token stays useful.
    return {"status": "logged out"}


# ---------- Sessions & history ----------


@app.get("/api/sessions")
def sessions(user: dict = Depends(current_user)) -> dict:
    return {"sessions": db.list_sessions(user["id"])}


@app.post("/api/sessions")
def new_session(user: dict = Depends(current_user)) -> dict:
    return {"session": db.create_session(user["id"])}


@app.get("/api/sessions/{session_id}/messages")
def messages(session_id: str, user: dict = Depends(current_user)) -> dict:
    session = owned_session(session_id, user)
    return {"session": session, "messages": db.list_messages(session_id)}


@app.patch("/api/sessions/{session_id}")
def rename(session_id: str, request: RenameRequest, user: dict = Depends(current_user)) -> dict:
    owned_session(session_id, user)
    db.rename_session(session_id, user["id"], request.title.strip())
    return {"status": "renamed"}


@app.delete("/api/sessions/{session_id}")
def delete(session_id: str, user: dict = Depends(current_user)) -> dict:
    owned_session(session_id, user)
    db.delete_session(session_id, user["id"])
    return {"status": "deleted"}


# ---------- Chat ----------


def prepare_chat(session_id: str, user: dict, message: str) -> tuple[dict, list]:
    session = owned_session(session_id, user)
    db.add_message(session_id, "user", message)
    if session["title"] == "New chat":
        title = message.strip().replace("\n", " ")[:48]
        db.rename_session(session_id, user["id"], title or "New chat")
        session["title"] = title
    history = db.list_messages(session_id)
    return session, build_messages(history)


@app.post("/api/sessions/{session_id}/chat")
def chat(session_id: str, request: ChatRequest, user: dict = Depends(current_user)) -> dict:
    session, messages = prepare_chat(session_id, user, request.message)
    try:
        response = get_chat_model().invoke(messages)
    except Exception as exc:  # provider/key errors surface as a clean 502
        raise HTTPException(status_code=502, detail=f"Model error: {exc}")
    answer = extract_text(response.content)
    saved = db.add_message(session_id, "assistant", answer)
    return {"answer": answer, "message": saved, "session_title": session["title"]}


@app.post("/api/sessions/{session_id}/chat/stream")
async def chat_stream(
    session_id: str, request: ChatRequest, user: dict = Depends(current_user)
) -> StreamingResponse:
    session, messages = prepare_chat(session_id, user, request.message)

    async def events():
        parts: list[str] = []
        try:
            async for chunk in get_chat_model().astream(messages):
                token = extract_text(chunk.content)
                if token:
                    parts.append(token)
                    yield f"data: {json.dumps({'token': token})}\n\n"
        except Exception as exc:
            yield f"data: {json.dumps({'error': f'Model error: {exc}'})}\n\n"
            return
        answer = "".join(parts)
        db.add_message(session_id, "assistant", answer)
        yield f"data: {json.dumps({'done': True, 'session_title': session['title']})}\n\n"

    return StreamingResponse(events(), media_type="text/event-stream")
