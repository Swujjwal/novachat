"""LangChain chat model: Gemini by default, Hugging Face as an option.

Set in .env:
    LLM_PROVIDER=gemini        (default) + GOOGLE_API_KEY
    LLM_PROVIDER=huggingface   + HUGGINGFACEHUB_API_TOKEN
"""

import os

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

SYSTEM_PROMPT = (
    "You are a helpful, professional AI assistant. Answer clearly and "
    "concisely, use markdown when it helps readability, and admit when "
    "you do not know something."
)

HISTORY_LIMIT = 20  # messages of context sent to the model


def provider_name() -> str:
    return os.getenv("LLM_PROVIDER", "gemini").lower()


def get_chat_model():
    if provider_name() == "huggingface":
        from langchain_huggingface import ChatHuggingFace, HuggingFaceEndpoint

        endpoint = HuggingFaceEndpoint(
            repo_id=os.getenv("HF_MODEL", "microsoft/Phi-3-mini-4k-instruct"),
            task="text-generation",
            max_new_tokens=1024,
            temperature=0.7,
        )
        return ChatHuggingFace(llm=endpoint)

    from langchain_google_genai import ChatGoogleGenerativeAI

    return ChatGoogleGenerativeAI(
        model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash"),
        temperature=0.7,
    )


def build_messages(history: list[dict]) -> list:
    """Turn stored history rows into LangChain messages with a system prompt."""
    messages: list = [SystemMessage(content=SYSTEM_PROMPT)]
    for row in history[-HISTORY_LIMIT:]:
        if row["role"] == "user":
            messages.append(HumanMessage(content=row["content"]))
        else:
            messages.append(AIMessage(content=row["content"]))
    return messages


def extract_text(content: object) -> str:
    """Providers return either plain text or a list of content blocks."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict) and block.get("type") == "text":
                parts.append(str(block.get("text", "")))
        return "".join(parts)
    return str(content)
