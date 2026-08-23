"""Scrape tastylive Concepts & Strategies articles and upload them to S3."""

from __future__ import annotations

import argparse
import re
import time
from pathlib import Path
from urllib.parse import urljoin, urlparse

import boto3
import requests
from bs4 import BeautifulSoup, Tag
from markdownify import markdownify

BASE_URL = "https://www.tastylive.com"
ARTICLE_PREFIX = "/concepts-strategies/"
# The full left-nav article list is only rendered on article pages, not on the
# /concepts-strategies landing page (which links to a single article).
INDEX_URL = f"{BASE_URL}{ARTICLE_PREFIX}10-options-strategies-every-trader-should-know"
MIN_EXPECTED_ARTICLES = 50
CRYPTO_TERMS = re.compile(
    r"(?:^|[-\s/])(crypto(?:currency)?|bitcoin|btc|ethereum|blockchain|nft|dogecoin|altcoin)(?:$|[-\s/])",
    re.IGNORECASE,
)
USER_AGENT = "Mozilla/5.0 (compatible; OptionsEducationKBDemo/1.0)"


class ArticleExtractionError(RuntimeError):
    """Raised when a non-crypto page does not contain extractable article content."""


def article_slugs(html: str) -> list[str]:
    """Return deterministic, unique non-crypto article slugs from the index."""
    soup = BeautifulSoup(html, "html.parser")
    slugs: set[str] = set()
    for anchor in soup.select(f'a[href^="{ARTICLE_PREFIX}"]'):
        path = urlparse(str(anchor.get("href", ""))).path.rstrip("/")
        if not path.startswith(ARTICLE_PREFIX):
            continue
        slug = path.removeprefix(ARTICLE_PREFIX)
        if slug and "/" not in slug and not CRYPTO_TERMS.search(slug):
            slugs.add(slug)
    return sorted(slugs)


def extract_article(html: str, source_url: str) -> tuple[str, str] | None:
    """Extract article title and readable Markdown, or None for crypto content."""
    soup = BeautifulSoup(html, "html.parser")
    heading = soup.find("h1")
    title = heading.get_text(" ", strip=True) if heading else ""
    document_title = soup.title.get_text(" ", strip=True) if soup.title else ""
    if CRYPTO_TERMS.search(f" {title} {document_title} "):
        return None

    # tastylive currently renders concept pages without semantic main/article tags. Its
    # styled-component class has a stable descriptive prefix followed by a generated suffix.
    # Retain semantic selectors as fallbacks in case the site improves its markup later.
    main = (
        soup.select_one('[class*="Main__ConceptContainer"]')
        or soup.find("main")
        or soup.find("article")
        or soup.select_one('[role="main"]')
    )
    if not isinstance(main, Tag):
        raise ArticleExtractionError(f"Article content container not found: {source_url}")

    for unwanted in main.select("script, style, nav, aside, form, button, noscript"):
        unwanted.decompose()
    if heading and main.find("h1"):
        main.find("h1").decompose()

    body = markdownify(str(main), heading_style="ATX", bullets="-").strip()
    body = re.sub(r"\n{3,}", "\n\n", body)
    if not title:
        raise ArticleExtractionError(f"Article title not found: {source_url}")
    if len(body) < 200:
        raise ArticleExtractionError(
            f"Extracted article content is unexpectedly short ({len(body)} characters): "
            f"{source_url}"
        )
    return title, f"# {title}\n\nSource: {source_url}\n\n{body}\n"


def scrape(output_dir: Path, delay_seconds: float = 0.5) -> list[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})

    index_response = session.get(INDEX_URL, timeout=30)
    index_response.raise_for_status()
    slugs = article_slugs(index_response.text)
    if len(slugs) < MIN_EXPECTED_ARTICLES:
        raise RuntimeError(
            f"Found only {len(slugs)} article links (expected at least "
            f"{MIN_EXPECTED_ARTICLES}); the tastylive page structure may have changed"
        )

    written: list[Path] = []
    for position, slug in enumerate(slugs, start=1):
        url = urljoin(BASE_URL, f"{ARTICLE_PREFIX}{slug}")
        response = session.get(url, timeout=30)
        response.raise_for_status()
        extracted = extract_article(response.text, url)
        if extracted is None:
            # Crypto slugs are filtered before fetching. This second check catches crypto
            # pages whose slug did not contain an obvious crypto keyword.
            print(f"[{position}/{len(slugs)}] skipped crypto article {slug}")
        else:
            _, content = extracted
            destination = output_dir / f"{slug}.md"
            destination.write_text(content, encoding="utf-8")
            written.append(destination)
            print(f"[{position}/{len(slugs)}] wrote {destination.name}")
        if position != len(slugs):
            time.sleep(delay_seconds)
    return written


def upload(files: list[Path], bucket: str) -> None:
    s3 = boto3.client("s3")
    for file_path in files:
        s3.upload_file(
            str(file_path),
            bucket,
            f"articles/{file_path.name}",
            ExtraArgs={"ContentType": "text/markdown"},
        )
    print(f"Uploaded {len(files)} articles to s3://{bucket}/articles/")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--bucket",
        help="Document bucket name (or set DOCUMENT_BUCKET_NAME)",
    )
    parser.add_argument("--output-dir", type=Path, default=Path("data/articles"))
    parser.add_argument("--delay", type=float, default=0.5)
    parser.add_argument("--no-upload", action="store_true", help="Only write local Markdown files")
    return parser.parse_args()


def main() -> None:
    import os

    args = parse_args()
    files = scrape(args.output_dir, max(args.delay, 0))
    print(f"Scraped {len(files)} non-crypto articles")
    if not args.no_upload:
        bucket = args.bucket or os.getenv("DOCUMENT_BUCKET_NAME", "")
        if not bucket:
            raise SystemExit("Provide --bucket or set DOCUMENT_BUCKET_NAME")
        upload(files, bucket)


if __name__ == "__main__":
    main()
