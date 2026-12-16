import json

import main
from tests.test_markdown import ARTICLE


def test_dry_run_writes_markdown_and_summary(tmp_path, monkeypatch):
    articles = [dict(ARTICLE, id=100 + i, title=f"Article {i}") for i in range(3)]
    monkeypatch.setattr(main, "fetch_articles", lambda locale, limit: articles)
    out, artifact = tmp_path / "articles", tmp_path / "last_run.json"
    code = main.main(["--dry-run", "--limit", "3", "--out-dir", str(out), "--artifact", str(artifact)])
    assert code == 0
    assert sorted(p.name for p in out.iterdir()) == ["100-article-0.md", "101-article-1.md", "102-article-2.md"]
    summary = json.loads(artifact.read_text())
    assert summary["scraped"] == 3 and summary["dry_run"] is True


def test_aborts_when_too_few_articles(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "fetch_articles", lambda locale, limit: [ARTICLE])
    assert main.main(["--dry-run", "--out-dir", str(tmp_path), "--artifact", str(tmp_path / "a.json")]) == 2
