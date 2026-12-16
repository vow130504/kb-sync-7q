"""Tiny support-bot chat UI (bonus): FastAPI + Gemini with the File Search tool.

    uvicorn web.app:app --reload   ->  http://localhost:8000
"""
import logging
import os
import time

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from google import genai
from google.genai import errors, types
from pydantic import BaseModel

load_dotenv()
SYSTEM_PROMPT = """You are OptiBot, the customer-support bot for OptiSigns.com.
• Tone: helpful, factual, concise.
• Only answer using the uploaded docs.
• Max 5 bullet points; else link to the doc.
• Cite up to 3 "Article URL:" lines per reply."""

log = logging.getLogger("web")

# Models tried in order. A busy model (503) or a rate-limited one (429) is skipped
# and the next one is used, so one overloaded model doesn't take the bot down.
DEFAULT_MODELS = "gemini-3.8-flash,gemini-3.5-flash-lite,gemini-3.6-flash"
RETRYABLE_CODES = {429, 500, 503, 504}

# Circuit breaker: a model that just answered 503/429 is skipped for a while, so later
# questions go straight to a model that works instead of waiting on the busy one again.
BUSY_COOLDOWN_S = float(os.getenv("MODEL_COOLDOWN_S") or 300)
_busy_until: dict[str, float] = {}

# No SDK-level retries: falling back to another model is faster than waiting on a busy one.
client = genai.Client(
    api_key=os.getenv("GEMINI_API_KEY") or os.getenv("API_KEY"),
    http_options=types.HttpOptions(retry_options=types.HttpRetryOptions(attempts=1)),
)
app = FastAPI(title="Support bot")


class BotUnavailable(RuntimeError):
    """Every configured model is busy or rate-limited right now."""


def model_candidates() -> list[str]:
    """Configured models, with ones that are cooling down moved to the end (still tried as a last resort)."""
    raw = os.getenv("GEMINI_MODEL") or DEFAULT_MODELS
    models = [m.strip() for m in raw.split(",") if m.strip()]
    now = time.monotonic()
    return [m for m in models if _busy_until.get(m, 0) <= now] + [m for m in models if _busy_until.get(m, 0) > now]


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
    config = types.GenerateContentConfig(
        system_instruction=SYSTEM_PROMPT,
        tools=[types.Tool(file_search=types.FileSearch(file_search_store_names=[os.environ["FILE_SEARCH_STORE"]]))],
    )
    resp, used, failures = None, None, []
    for model in model_candidates():
        try:
            resp = client.models.generate_content(model=model, contents=contents, config=config)
            used = model
            _busy_until.pop(model, None)
            break
        except errors.APIError as e:
            if e.code not in RETRYABLE_CODES:
                raise  # wrong key, bad request... -> a real bug, don't hide it
            log.warning("model %s unavailable (%s), trying next", model, e.code)
            _busy_until[model] = time.monotonic() + BUSY_COOLDOWN_S
            failures.append(f"{model}: {e.code}")
    if resp is None:
        raise BotUnavailable("all models busy - " + ", ".join(failures))
    text = resp.text or ""
    sources = sources_from(resp)
    # Guarantee citations even if the model forgot to write them
    if sources and "Article URL:" not in text:
        text += "\n\n" + "\n".join(f"Article URL: {u}" for u in sources)
    return {"answer": text, "sources": sources, "model": used}


@app.get("/")
def index():
    return FileResponse(os.path.join(os.path.dirname(__file__), "index.html"))


@app.post("/api/chat")
def chat(body: Ask):
    try:
        return answer(body.question, body.history)
    except BotUnavailable as e:
        log.warning("%s", e)
        return JSONResponse(
            status_code=503,
            content={"error": "The assistant is busy right now. Please try again in a minute."},
        )
