"""Tiny support-bot chat UI (bonus): FastAPI + Gemini with the File Search tool.

    uvicorn web.app:app --reload   ->  http://localhost:8000
"""
import os

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.responses import FileResponse
from google import genai
from google.genai import types
from pydantic import BaseModel

load_dotenv()
SYSTEM_PROMPT = """You are OptiBot, the customer-support bot for OptiSigns.com.
• Tone: helpful, factual, concise.
• Only answer using the uploaded docs.
• Max 5 bullet points; else link to the doc.
• Cite up to 3 "Article URL:" lines per reply."""

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY") or os.getenv("API_KEY"))
app = FastAPI(title="Support bot")


class Turn(BaseModel):
    role: str  # "user" | "model"
    text: str


class Ask(BaseModel):
    question: str
    history: list[Turn] = []  # keeps multi-turn context (sent back by the browser)


def sources_from(resp) -> list[str]:
    """Article URLs of the chunks Gemini actually retrieved (from grounding metadata)."""
    urls: list[str] = []
    try:
        for ch in resp.candidates[0].grounding_metadata.grounding_chunks or []:
            ctx = ch.retrieved_context
            meta = {m.key: m.string_value for m in (ctx.custom_metadata or [])} if ctx else {}
            url = meta.get("url")
            if url and url not in urls:
                urls.append(url)
    except (AttributeError, IndexError, TypeError):
        pass
    return urls[:3]


def answer(question: str, history: list[Turn] | None = None) -> dict:
    contents = [types.Content(role=t.role, parts=[types.Part(text=t.text)]) for t in (history or [])]
    contents.append(types.Content(role="user", parts=[types.Part(text=question)]))
    resp = client.models.generate_content(
        model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash"),
        contents=contents,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            tools=[types.Tool(file_search=types.FileSearch(file_search_store_names=[os.environ["FILE_SEARCH_STORE"]]))],
        ),
    )
    text = resp.text or ""
    sources = sources_from(resp)
    # Guarantee citations even if the model forgot to write them
    if sources and "Article URL:" not in text:
        text += "\n\n" + "\n".join(f"Article URL: {u}" for u in sources)
    return {"answer": text, "sources": sources}


@app.get("/")
def index():
    return FileResponse(os.path.join(os.path.dirname(__file__), "index.html"))


@app.post("/api/chat")
def chat(body: Ask):
    return answer(body.question, body.history)
