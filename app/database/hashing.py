import hashlib
import json

from app.crawler.models import CrawledPage


def generate_content_hash(page: CrawledPage) -> str:

    content_data = {
        "title": page.title,
        "description": page.description,
        "headings": page.headings,
        "content": page.content,
        "keywords_found": page.keywords_found,
    }

    normalized_content = json.dumps(
        content_data,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )

    return hashlib.sha256(normalized_content.encode("utf-8")).hexdigest()
