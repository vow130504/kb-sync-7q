"""Turn Zendesk article HTML into clean, self-contained Markdown."""
from __future__ import annotations

import hashlib
import re
import unicodedata
from dataclasses import dataclass
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup
from markdownify import MarkdownConverter

from .scraper import BASE_URL

ARTICLE_LINK_RE = re.compile(r"/hc/[\w-]+/articles/(\d+)")
NOISE_TAGS = ("script", "style", "nav", "form", "button", "noscript", "svg", "header", "footer")
NOISE_CLASSES = re.compile(r"(breadcrumb|share|vote|related|promoted|advert|ads?\b|cookie)", re.I)


@dataclass
class Doc:
    article_id: str
    title: str
    url: str
    filename: str
    markdown: str
    updated_at: str

    @property
    def content_hash(self) -> str:
        return hashlib.sha256(self.markdown.encode("utf-8")).hexdigest()


def slugify(text: str, max_len: int = 80) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = re.sub(r"[^a-zA-Z0-9]+", "-", text).strip("-").lower()
    return text[:max_len].rstrip("-") or "article"


def filename_for(article: dict) -> str:
    # id prefix guarantees uniqueness even if two titles collide
    return f"{article['id']}-{slugify(article['title'])}.md"


class _Converter(MarkdownConverter):
    """markdownify with fenced code blocks that keep the language hint."""

    def convert_pre(self, el, text, *args, **kwargs):
        code = el.find("code")
        lang = ""
        if code is not None:
            for cls in code.get("class", []) or []:
                if cls.startswith(("language-", "lang-")):
                    lang = cls.split("-", 1)[1]
        body = el.get_text().strip("\n")
        return f"\n\n```{lang}\n{body}\n```\n\n"


def clean_html(html: str, id_to_file: dict[str, str]) -> BeautifulSoup:
    soup = BeautifulSoup(html, "html.parser")

    for tag in soup(NOISE_TAGS):
        tag.decompose()
    for tag in soup.find_all(class_=NOISE_CLASSES):
        tag.decompose()

    # Embedded videos -> plain links (iframes are lost by Markdown otherwise)
    for iframe in soup.find_all("iframe"):
        src = iframe.get("src", "")
        if src.startswith("//"):
            src = "https:" + src
        if src:
            p = soup.new_tag("p")
            a = soup.new_tag("a", href=src)
            a.string = "Embedded video" if re.search(r"youtube|vimeo|wistia", src) else "Embedded content"
            p.append(a)
            iframe.replace_with(p)
        else:
            iframe.decompose()

    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        m = ARTICLE_LINK_RE.search(href)
        if m and m.group(1) in id_to_file:
            # link to another scraped article -> relative link to its .md file
            frag = urlparse(href).fragment
            a["href"] = id_to_file[m.group(1)] + (f"#{frag}" if frag else "")
        elif href.startswith("/"):
            a["href"] = urljoin(BASE_URL, href)

    for img in soup.find_all("img", src=True):
        img["src"] = urljoin(BASE_URL, img["src"])
        if not img.get("alt"):
            img["alt"] = "image"

    return soup


def tidy(md: str) -> str:
    md = md.replace(" ", " ").replace("​", "")
    md = re.sub(r"[ \t]+\n", "\n", md)
    md = re.sub(r"\n{3,}", "\n\n", md)
    return md.strip() + "\n"


def article_to_doc(article: dict, id_to_file: dict[str, str]) -> Doc:
    url = article["html_url"]
    soup = clean_html(article["body"], id_to_file)
    body = _Converter(heading_style="ATX", bullets="-", strong_em_symbol="*").convert_soup(soup)
    # URL appears at the top AND bottom so it survives chunking either way
    md = f"# {article['title'].strip()}\n\nArticle URL: {url}\n\n{body}\n\n---\nArticle URL: {url}\n"
    return Doc(
        article_id=str(article["id"]),
        title=article["title"].strip(),
        url=url,
        filename=filename_for(article),
        markdown=tidy(md),
        updated_at=article.get("updated_at", ""),
    )
