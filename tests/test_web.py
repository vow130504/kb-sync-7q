import os
from types import SimpleNamespace as NS

os.environ.setdefault("GEMINI_API_KEY", "test")
from web.app import sources_from  # noqa: E402


def chunk(url):
    return NS(retrieved_context=NS(custom_metadata=[NS(key="url", string_value=url)]))


def test_sources_deduped_and_capped_at_3():
    resp = NS(candidates=[NS(grounding_metadata=NS(grounding_chunks=[chunk(u) for u in "aabcde"]))])
    assert sources_from(resp) == ["a", "b", "c"]


def test_sources_missing_metadata_is_safe():
    assert sources_from(NS(candidates=[NS(grounding_metadata=None)])) == []
