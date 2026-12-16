from kbsync.markdown import article_to_doc, slugify

ARTICLE = {
    "id": 111,
    "title": "How to Add a YouTube Video",
    "html_url": "https://support.optisigns.com/hc/en-us/articles/111-how-to-add",
    "updated_at": "2026-01-01T00:00:00Z",
    "body": """
<nav>Home &gt; Apps</nav>
<script>track()</script>
<h2>Steps</h2>
<p>Open <a href="/hc/en-us/articles/222-other#setup">the setup guide</a> and
<a href="/hc/en-us/sections/5">a section</a>.</p>
<ol><li>Click <strong>Files/Assets</strong></li><li>Choose YouTube</li></ol>
<iframe src="//www.youtube.com/embed/abc"></iframe>
<pre><code class="language-json">{"a": 1}</code></pre>
<img src="/hc/article_attachments/1.png">
<div class="article-votes">Was this helpful?</div>
""",
}
ID_TO_FILE = {"111": "111-how-to-add-a-youtube-video.md", "222": "222-other.md"}


def doc():
    return article_to_doc(ARTICLE, ID_TO_FILE)


def test_title_url_and_headings():
    md = doc().markdown
    assert md.startswith("# How to Add a YouTube Video\n")
    assert md.count("Article URL: https://support.optisigns.com/hc/en-us/articles/111-how-to-add") == 2
    assert "## Steps" in md


def test_noise_removed():
    md = doc().markdown
    assert "track()" not in md and "Home > Apps" not in md and "Was this helpful" not in md


def test_links_rewritten():
    md = doc().markdown
    assert "(222-other.md#setup)" in md                      # internal article -> relative .md
    assert "(https://support.optisigns.com/hc/en-us/sections/5)" in md  # other root-relative -> absolute
    assert "[Embedded video](https://www.youtube.com/embed/abc)" in md
    assert "https://support.optisigns.com/hc/article_attachments/1.png" in md


def test_code_block_and_list():
    md = doc().markdown
    assert '```json\n{"a": 1}\n```' in md
    assert "1. Click **Files/Assets**" in md


def test_hash_stable_and_sensitive():
    a, b = doc(), doc()
    assert a.content_hash == b.content_hash
    changed = dict(ARTICLE, body=ARTICLE["body"] + "<p>new</p>")
    assert article_to_doc(changed, ID_TO_FILE).content_hash != a.content_hash


def test_slugify():
    assert slugify("How to Add a YouTube Video?!") == "how-to-add-a-youtube-video"
    assert slugify("") == "article"
