import gzip
import xml.etree.ElementTree as ET

from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

CATEGORY_TERMS = {
    "pricing": ["pricing", "price", "plans", "packages"],
    "product": [
        "product",
        "products",
        "features",
        "solutions",
        "platform",
        "capabilities",
    ],
    "careers": ["career", "careers", "jobs", "hiring"],
    "blog": ["blog", "articles", "news", "insights"],
}

FALLBACK_SITEMAP_PATHS = [
    "/sitemap.xml",
    "/sitemap_index.xml",
    "/sitemap-index.xml",
    "/sitemap.xml.gz",
]


def classify_page(url: str, anchor_text: str = "") -> str | None:
    searchable_text = f"{url} {anchor_text}".lower()

    for category, terms in CATEGORY_TERMS.items():
        if any(term in searchable_text for term in terms):
            return category

    return None


def is_same_site(url: str, base_url: str) -> bool:
    base_host = (urlparse(base_url).hostname or "").lower()
    candidate_host = (urlparse(url).hostname or "").lower()

    base_host = base_host.removeprefix("www.")
    candidate_host = candidate_host.removeprefix("www.")

    return candidate_host == base_host or candidate_host.endswith("." + base_host)


def extract_robots_sitemaps(
    session,
    base_url: str,
    timeout: int = 15,
) -> tuple[list[str], list[str]]:
    """
    Extract sitemap locations declared in robots.txt.

    Returns:
        Sitemap URLs and errors encountered while reading robots.txt.
    """

    robots_url = urljoin(base_url, "/robots.txt")

    try:
        response = session.get(robots_url, timeout=timeout)

        # A missing robots.txt is not necessarily an error.
        if response.status_code == 404:
            return [], []

        response.raise_for_status()

        sitemap_urls = []

        for line in response.text.splitlines():
            line = line.strip()

            if line.lower().startswith("sitemap:"):
                sitemap_url = line.split(":", 1)[1].strip()
                sitemap_url = urljoin(robots_url, sitemap_url)

                if sitemap_url and sitemap_url not in sitemap_urls:
                    sitemap_urls.append(sitemap_url)

        return sitemap_urls, []

    except Exception as error:
        return [], [f"{robots_url}: {type(error).__name__}: {error}"]


def _parse_sitemap_document(response):
    """
    Parse XML sitemap content, including gzip-compressed documents.
    """

    content = response.content

    if content[:2] == b"\x1f\x8b":
        content = gzip.decompress(content)

    root = ET.fromstring(content)

    root_type = root.tag.split("}")[-1]

    locations = [
        element.text.strip()
        for element in root.iter()
        if element.tag.split("}")[-1] == "loc" and element.text and element.text.strip()
    ]

    return root_type, locations


def extract_sitemap_inventory(
    session,
    base_url: str,
    timeout: int = 15,
    max_sitemaps: int = 50,
) -> tuple[list[str], bool, list[str]]:
    """
    Discover sitemap URLs using robots.txt first, then fallback locations.

    Supports nested sitemap indexes and gzip-compressed sitemaps.

    Returns:
        sitemap page URLs,
        whether discovery was complete,
        discovery errors.
    """

    robots_sitemaps, errors = extract_robots_sitemaps(
        session,
        base_url,
        timeout,
    )

    using_fallback = not robots_sitemaps

    if robots_sitemaps:
        initial_sitemaps = robots_sitemaps
    else:
        initial_sitemaps = [urljoin(base_url, path) for path in FALLBACK_SITEMAP_PATHS]

    pending = [(url, using_fallback) for url in initial_sitemaps]

    visited = set()
    page_urls = []

    successful_urlsets = 0
    fallback_found = False

    while pending:

        if len(visited) >= max_sitemaps:
            errors.append(f"Maximum sitemap limit reached: {max_sitemaps}")
            break

        sitemap_url, is_fallback = pending.pop(0)

        if sitemap_url in visited:
            continue

        visited.add(sitemap_url)

        if not is_same_site(sitemap_url, base_url):
            errors.append(f"External sitemap skipped: {sitemap_url}")
            continue

        try:
            response = session.get(
                sitemap_url,
                timeout=timeout,
            )

            # Missing fallback locations are expected.
            if is_fallback and response.status_code == 404:
                continue

            response.raise_for_status()

            root_type, locations = _parse_sitemap_document(response)

            if is_fallback and not fallback_found:
                fallback_found = True

                # We found a valid fallback sitemap.
                # Do not probe the remaining fallback paths.
                pending = [item for item in pending if not item[1]]

            if root_type == "sitemapindex":

                if not locations:
                    errors.append(f"Empty sitemap index: {sitemap_url}")
                    continue

                for location in locations:

                    if not is_same_site(location, base_url):
                        errors.append(f"External sitemap skipped: {location}")
                        continue

                    if location not in visited and not any(
                        queued_url == location for queued_url, _ in pending
                    ):
                        pending.append((location, False))

            elif root_type == "urlset":

                successful_urlsets += 1

                for location in locations:
                    if is_same_site(location, base_url):
                        page_urls.append(location)

            else:
                errors.append(f"Unsupported sitemap document: {sitemap_url}")

        except Exception as error:
            errors.append(f"{sitemap_url}: {type(error).__name__}: {error}")

    if not successful_urlsets:
        errors.append("No usable sitemap URL set was discovered.")

    complete = successful_urlsets > 0 and not pending and not errors

    return list(dict.fromkeys(page_urls)), complete, errors


def extract_sitemap_urls(
    session,
    base_url: str,
    timeout: int = 15,
) -> list[str]:
    """
    Backwards-compatible sitemap extraction function.
    """

    urls, _, _ = extract_sitemap_inventory(
        session,
        base_url,
        timeout,
    )

    return urls


def discover_pages_with_metadata(
    competitor,
    homepage_html: str,
    session,
    timeout: int = 15,
) -> dict:
    """
    Discover relevant pages and retain sitemap metadata.
    """

    discovered = {}

    base_url = str(competitor.base_url)

    # 1. Manually configured pages.

    for category, urls in competitor.pages.items():
        for url in urls:
            url = str(url)

            if is_same_site(url, base_url):
                discovered[url] = category

    observed_urls = list(discovered.keys())
    observed_set = set(observed_urls)

    # 2. Homepage links.

    soup = BeautifulSoup(homepage_html, "html.parser")

    for link in soup.find_all("a", href=True):

        full_url = urljoin(base_url, link["href"])

        if not is_same_site(full_url, base_url):
            continue

        if full_url not in observed_set:
            observed_urls.append(full_url)
            observed_set.add(full_url)

        category = classify_page(
            full_url,
            link.get_text(" ", strip=True),
        )

        if category:
            discovered.setdefault(full_url, category)

    # 3. Sitemap inventory.

    sitemap_urls, sitemap_complete, errors = extract_sitemap_inventory(
        session,
        base_url,
        timeout,
    )

    for url in sitemap_urls:

        if url not in observed_set:
            observed_urls.append(url)
            observed_set.add(url)

        category = classify_page(url)

        if category:
            discovered.setdefault(url, category)

    return {
        "pages": list(discovered.items()),
        "discovered_urls": observed_urls,
        "sitemap_urls": sitemap_urls,
        "discovery_complete": sitemap_complete,
        "discovery_errors": errors,
    }


def discover_pages(
    competitor,
    homepage_html: str,
    session,
    timeout: int = 15,
) -> list[tuple[str, str]]:
    """
    Backwards-compatible discovery function.
    """

    result = discover_pages_with_metadata(
        competitor,
        homepage_html,
        session,
        timeout,
    )

    return result["pages"]
