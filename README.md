# NovaChat — Professional AI Chatbot

A full-stack chatbot built with **FastAPI + LangChain**, with user
accounts, saved chat sessions, full history, streaming answers, and a
polished ChatGPT-style UI.

## Features

- **Login / logout / register** — JWT auth, passwords hashed with PBKDF2
- **Chat sessions** — create, search, rename, delete; every user sees
  only their own chats (ownership checked on every request)
- **Chat history** — all messages saved in SQLite and reloaded on login;
  the last 20 messages are sent as context so the bot remembers the
  conversation
- **Streaming answers** — tokens appear live via Server-Sent Events
- **Two model providers** — Gemini (default) or Hugging Face, switched
  by one environment variable
- **Professional UI** — dark theme, sidebar, suggestion cards, markdown
  + code-block rendering, mobile responsive

## Stack

| Layer | Tech |
|---|---|
| Frontend | HTML/CSS/JS served by FastAPI (`static/index.html`) |
| Backend | FastAPI (`app/main.py`) |
| LLM | LangChain — `ChatGoogleGenerativeAI` or `ChatHuggingFace` |
| Database | SQLite (`app/db.py`) — swap for Postgres when deploying |
| Auth | JWT (HS256) + PBKDF2 password hashing (`app/auth.py`) |

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # add your Gemini key + a JWT secret
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000 — register an account and start chatting.
API docs are at http://127.0.0.1:8000/docs.

## Use Hugging Face instead of Gemini

In `.env`:

```
LLM_PROVIDER=huggingface
HUGGINGFACEHUB_API_TOKEN=hf_your_token
HF_MODEL=microsoft/Phi-3-mini-4k-instruct
```

Note: Hugging Face serves models through Inference Providers, and which
models are available changes over time. If a model errors, pick another
instruct model from huggingface.co and set `HF_MODEL` to its repo id.

## Deploy on Railway

1. **New Project → Deploy from GitHub repo** and pick this repository.
   Railway builds the `Dockerfile` (see `railway.json`) and health-checks
   `/api/health`.
2. In the service **Variables**, set:
   - `GOOGLE_API_KEY` — your Gemini key
   - `JWT_SECRET` — a long random string
   - `LLM_PROVIDER=gemini` and `GEMINI_MODEL=gemini-3.5-flash`
3. **Attach a Volume** to the service with mount path `/data`, so the
   SQLite database (accounts + chat history) survives redeploys.
4. **Settings → Networking → Generate Domain** for the public URL.
   Railway injects `PORT`; the app listens on it automatically.

Every push to `main` redeploys automatically.

## API

| Endpoint | Description |
|---|---|
| `POST /api/auth/register` | Create account, returns JWT |
| `POST /api/auth/login` | Login, returns JWT |
| `GET /api/auth/me` | Current user |
| `POST /api/auth/logout` | Logout (client deletes token) |
| `GET /api/sessions` | List my chat sessions |
| `POST /api/sessions` | New chat session |
| `GET /api/sessions/{id}/messages` | Session + full history |
| `PATCH /api/sessions/{id}` | Rename session |
| `DELETE /api/sessions/{id}` | Delete session + history |
| `POST /api/sessions/{id}/chat` | Send message, get full answer |
| `POST /api/sessions/{id}/chat/stream` | Send message, stream answer (SSE) |

## Security notes

- Never commit `.env`; set a long random `JWT_SECRET` before deploying.
- Passwords are never stored in plain text (PBKDF2, 200k iterations).
- Every session endpoint verifies the session belongs to the caller.
- For production: use Postgres, HTTPS, and httpOnly cookies instead of
  localStorage tokens.

## Roadmap ideas

- [ ] RAG mode: chat with uploaded PDFs (Project 1 integration)
- [ ] LangGraph agent tools (web search, calculator)
- [ ] Deploy on Render/Railway with Postgres
- [ ] Rate limiting + usage tracking per user
