import re

from bs4 import BeautifulSoup

from app.crawler.models import CrawledPage


def clean_text(text: str) -> str:
    """
    Remove unnecessary whitespace and normalize text.
    """

    text = re.sub(r"\s+", " ", text)

    return text.strip()


def extract_page(
    html: str,
    url: str,
    competitor_name: str,
    category: str,
    keywords: list[str],
    status_code: int,
) -> CrawledPage:

    soup = BeautifulSoup(html, "html.parser")

    # Remove elements that usually contain
    # irrelevant website information.

    for element in soup(
        ["script", "style", "noscript", "svg", "nav", "footer", "header", "aside"]
    ):
        element.decompose()

    # Extract page title.

    title = None

    if soup.title:
        title = clean_text(soup.title.get_text())

    # Extract meta description.

    description = None

    meta_description = soup.find("meta", attrs={"name": "description"})

    if meta_description:
        description = clean_text(meta_description.get("content", ""))

    # Extract headings.

    headings = []

    for heading in soup.find_all(["h1", "h2", "h3"]):

        text = clean_text(heading.get_text(" ", strip=True))

        if text and text not in headings:
            headings.append(text)

    # Prefer the main content area.

    main_content = soup.find("main") or soup.find("article") or soup.body or soup

    # Extract paragraphs and list items.

    content_parts = []

    for element in main_content.find_all(["p", "li"]):

        text = clean_text(element.get_text(" ", strip=True))

        if text and text not in content_parts:
            content_parts.append(text)

    # Fallback if the page doesn't use paragraphs.

    if not content_parts:

        content_parts = [clean_text(main_content.get_text(" ", strip=True))]

    content = "\n".join(content_parts)

    # Limit content size to avoid unnecessarily
    # large records and future LLM token costs.

    content = content[:20000]

    # Identify keywords appearing in the content.

    searchable_content = (
        f"{title or ''} " f"{description or ''} " f"{content}"
    ).casefold()

    keywords_found = [
        keyword for keyword in keywords if keyword.casefold() in searchable_content
    ]

    return CrawledPage(
        competitor_name=competitor_name,
        url=url,
        category=category,
        title=title,
        description=description,
        headings=headings,
        content=content,
        keywords_found=keywords_found,
        status_code=status_code,
    )
