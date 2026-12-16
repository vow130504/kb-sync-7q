from types import SimpleNamespace as NS

import kbsync.sync as sync_mod
from kbsync.markdown import Doc
from kbsync.sync import FileSearchSync, build_plan, estimate_chunks


def mkdoc(aid, text):
    return Doc(aid, f"T{aid}", f"https://x/{aid}", f"{aid}.md", text, "")


def test_plan_add_update_skip_delete():
    d1, d2, d3 = mkdoc("1", "same"), mkdoc("2", "changed"), mkdoc("3", "new")
    remote = {
        "1": {"name": "doc1", "hash": d1.content_hash},
        "2": {"name": "doc2", "hash": "old"},
        "9": {"name": "doc9", "hash": "x"},
    }
    p = build_plan([d1, d2, d3], remote, allow_delete=True)
    assert [d.article_id for d in p.add] == ["3"]
    assert [(d.article_id, n) for d, n in p.update] == [("2", "doc2")]
    assert [d.article_id for d in p.skip] == ["1"]
    assert p.delete == [("9", "doc9")]
    assert build_plan([d1], remote, allow_delete=False).delete == []


def test_estimate_chunks():
    assert estimate_chunks("hello") == 1
    assert estimate_chunks("word " * 5000) > 1


class FakeGemini:
    """Minimal in-memory stand-in for google.genai.Client (no network, no key)."""

    def __init__(self):
        self.docs = {}  # name -> custom_metadata list
        self.n = 0
        self.file_search_stores = NS(
            list=lambda: [],
            create=lambda config: NS(name="fileSearchStores/s1", display_name=config["display_name"]),
            upload_to_file_search_store=self._upload,
            documents=NS(
                list=lambda parent: [NS(name=k, custom_metadata=v) for k, v in self.docs.items()],
                delete=lambda name, config: self.docs.pop(name),
            ),
        )
        self.operations = NS(get=lambda op: op)

    def _upload(self, file_search_store_name, file, config):
        assert config["mime_type"] == "text/markdown"
        self.n += 1
        meta = [NS(key=m["key"], string_value=m["string_value"]) for m in config["custom_metadata"]]
        self.docs[f"{file_search_store_name}/documents/d{self.n}"] = meta
        return NS(done=True, error=None)


def article_ids(client):
    return sorted(m.string_value for meta in client.docs.values() for m in meta if m.key == "article_id")


def test_end_to_end_delta(monkeypatch):
    monkeypatch.setattr(sync_mod, "UPLOAD_DELAY_S", 0)
    client = FakeGemini()
    s = FileSearchSync(client)
    docs = [mkdoc("1", "a"), mkdoc("2", "b")]
    s.apply(build_plan(docs, s.remote_index(), True))
    assert article_ids(client) == ["1", "2"]

    # second run: nothing changed -> everything skipped, no uploads
    p = build_plan(docs, s.remote_index(), True)
    assert (len(p.add), len(p.update), len(p.skip)) == (0, 0, 2)

    # article 2 edited, article 1 removed upstream
    s.apply(build_plan([mkdoc("2", "b2")], s.remote_index(), True))
    assert article_ids(client) == ["2"]
    assert len(client.docs) == 1
