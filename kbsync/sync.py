"""Delta-sync Markdown docs into a Google Gemini File Search store (free tier).

State lives *in the store itself*: every document carries custom metadata
{article_id, content_hash, url}. The daily job therefore needs no database or
volume - it lists remote documents, compares hashes, and uploads only the delta.
"""
from __future__ import annotations

import io
import logging
import math
import time
from dataclasses import dataclass, field

from .config import env_float, env_int
from .markdown import Doc

log = logging.getLogger(__name__)



def chunk_settings() -> tuple[int, int]:
    """(max tokens per chunk, overlap tokens), read at call time so .env values apply."""
    return env_int("CHUNK_MAX_TOKENS", 500), env_int("CHUNK_OVERLAP_TOKENS", 100)


def upload_delay_s() -> float:
    return env_float("UPLOAD_DELAY_S", 1.0)  # be gentle with free-tier rate limits


def estimate_tokens(text: str) -> int:
    # Gemini doesn't expose its chunk count; ~4 chars per token is the usual rule of thumb for English.
    return math.ceil(len(text) / 4)


def estimate_chunks(text: str) -> int:
    """Chunks the white-space chunker will roughly produce for this text."""
    max_tokens, overlap = chunk_settings()
    n = estimate_tokens(text)
    if n <= max_tokens:
        return 1
    step = max_tokens - overlap
    return 1 + math.ceil((n - max_tokens) / step)


@dataclass
class Plan:
    add: list[Doc] = field(default_factory=list)
    update: list[tuple[Doc, str]] = field(default_factory=list)  # (doc, old remote document name)
    skip: list[Doc] = field(default_factory=list)
    delete: list[tuple[str, str]] = field(default_factory=list)  # (article_id, remote document name)
    deferred: list[Doc] = field(default_factory=list)  # over this run's upload budget -> next run


def cap_plan(plan: Plan, max_uploads: int | None) -> Plan:
    """Limit how many documents one run may embed (protects the free-tier quota).

    Updates go first (keep existing answers fresh), then new articles. Whatever
    doesn't fit is *deferred*: it isn't in the store yet, so the next run's delta
    picks it up automatically - the backlog drains over a few daily runs.
    """
    if not max_uploads or max_uploads <= 0:
        return plan
    room = max_uploads
    keep_update, plan.update = plan.update[:room], plan.update[room:]
    room -= len(keep_update)
    deferred = [d for d, _ in plan.update]  # updates that didn't fit
    deferred += plan.add[room:]
    plan.add = plan.add[:room]
    plan.update = keep_update
    plan.deferred = deferred
    return plan


def build_plan(docs: list[Doc], remote: dict[str, dict], allow_delete: bool) -> Plan:
    """Pure function: compare local docs with what is already in the store."""
    plan = Plan()
    local_ids = set()
    for doc in docs:
        local_ids.add(doc.article_id)
        r = remote.get(doc.article_id)
        if r is None:
            plan.add.append(doc)
        elif r["hash"] != doc.content_hash:
            plan.update.append((doc, r["name"]))
        else:
            plan.skip.append(doc)
    if allow_delete:
        plan.delete = [(aid, r["name"]) for aid, r in remote.items() if aid not in local_ids]
    return plan


def _meta(doc_obj) -> dict[str, str]:
    return {m.key: m.string_value for m in (doc_obj.custom_metadata or []) if m.string_value is not None}


class FileSearchSync:
    def __init__(self, client, store_name: str | None = None, display_name: str = "kb-docs"):
        self.client = client
        self.display_name = display_name
        self.store = store_name or self._find_or_create()

    def _find_or_create(self) -> str:
        for s in self.client.file_search_stores.list():
            if s.display_name == self.display_name:
                log.info("using existing store %s", s.name)
                return s.name
        s = self.client.file_search_stores.create(config={"display_name": self.display_name})
        log.info("created store %s", s.name)
        return s.name

    def remote_index(self) -> dict[str, dict]:
        index: dict[str, dict] = {}
        for d in self.client.file_search_stores.documents.list(parent=self.store):
            meta = _meta(d)
            if meta.get("article_id"):
                index[meta["article_id"]] = {"name": d.name, "hash": meta.get("content_hash", "")}
        return index

    def _upload(self, doc: Doc) -> int:
        buf = io.BytesIO(doc.markdown.encode("utf-8"))
        max_tokens, overlap = chunk_settings()
        op = self.client.file_search_stores.upload_to_file_search_store(
            file_search_store_name=self.store,
            file=buf,
            config={
                "display_name": doc.filename,
                "mime_type": "text/markdown",
                "custom_metadata": [
                    {"key": "article_id", "string_value": doc.article_id},
                    {"key": "content_hash", "string_value": doc.content_hash},
                    {"key": "url", "string_value": doc.url},
                ],
                "chunking_config": {
                    "white_space_config": {
                        "max_tokens_per_chunk": max_tokens,
                        "max_overlap_tokens": overlap,
                    }
                },
            },
        )
        while not op.done:  # indexing is asynchronous
            time.sleep(2)
            op = self.client.operations.get(op)
        if op.error:
            raise RuntimeError(f"{doc.filename}: indexing failed: {op.error}")
        return estimate_chunks(doc.markdown)

    def _delete(self, name: str) -> None:
        # force=True also removes the document's chunks
        self.client.file_search_stores.documents.delete(name=name, config={"force": True})

    def apply(self, plan: Plan) -> int:
        """Execute the plan. Returns (estimated) number of chunks embedded.

        New versions are uploaded *before* old ones are removed, so a failed
        run never leaves the bot without an article. Uploads are sequential
        with a small delay to stay inside free-tier rate limits.
        """
        to_upload = plan.add + [d for d, _ in plan.update]
        chunks = 0
        delay = upload_delay_s()
        t0 = time.time()
        for i, doc in enumerate(to_upload, 1):
            chunks += self._upload(doc)
            log.info("[%d/%d] indexed %s", i, len(to_upload), doc.filename)
            time.sleep(delay)
        log.info("uploaded %d files in %.1fs", len(to_upload), time.time() - t0)
        for _doc, old in plan.update:
            self._delete(old)
        for _aid, name in plan.delete:
            self._delete(name)
        return chunks
