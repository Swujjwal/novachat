FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY static ./static
# Persistent data lives in /data (attach a Railway Volume mounted at /data
# so accounts and chat history survive redeploys).
RUN mkdir -p /data
ENV DATABASE_PATH=/data/chatbot.db
EXPOSE 8000
# Railway injects $PORT; default to 8000 for local Docker runs.
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
