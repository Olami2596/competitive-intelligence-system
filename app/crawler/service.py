import time

from datetime import datetime, timezone
from urllib.parse import urljoin
from urllib.robotparser import RobotFileParser

import requests

from app.crawler.discovery import discover_pages_with_metadata
from app.crawler.extractor import extract_page

from app.crawler.models import (
    CompetitorConfig,
    CrawlFailure,
    CrawlResult,
)


class CompetitorCrawler:

    def __init__(
        self,
        timeout: int = 15,
        max_pages: int = 20,
        delay_seconds: float = 1.0,
    ):

        self.timeout = timeout
        self.max_pages = max_pages
        self.delay_seconds = delay_seconds

        self.session = requests.Session()

        self.session.headers.update(
            {"User-Agent": ("CompetitiveIntelligenceBot/1.0 " "(website monitoring)")}
        )

        self.robots_cache = {}

    def _get_robots_parser(self, base_url: str):

        robots_url = urljoin(base_url, "/robots.txt")

        if robots_url in self.robots_cache:
            return self.robots_cache[robots_url]

        parser = RobotFileParser()
        parser.set_url(robots_url)

        try:

            response = self.session.get(
                robots_url,
                timeout=self.timeout,
            )

            if response.status_code == 200:
                parser.parse(response.text.splitlines())
            else:
                parser.parse([])

            self.robots_cache[robots_url] = parser

            return parser

        except requests.RequestException:

            return None

    def _is_allowed(self, url: str, base_url: str) -> bool:

        parser = self._get_robots_parser(base_url)

        if parser is None:
            return True

        return parser.can_fetch(
            "CompetitiveIntelligenceBot",
            url,
        )

    def _fetch_html(self, url: str, base_url: str):

        if not self._is_allowed(url, base_url):

            raise PermissionError("URL disallowed by robots.txt")

        time.sleep(self.delay_seconds)

        response = self.session.get(
            url,
            timeout=self.timeout,
        )

        response.raise_for_status()

        content_type = response.headers.get(
            "Content-Type",
            "",
        )

        if content_type and "html" not in content_type.lower():

            raise ValueError(f"Unsupported content type: {content_type}")

        return response

    def crawl(self, competitor: CompetitorConfig) -> CrawlResult:

        started_at = datetime.now(timezone.utc)

        pages = []
        failures = []

        base_url = str(competitor.base_url)

        discovered_urls = []
        sitemap_urls = []
        discovery_complete = False
        discovery_errors = []
        pages_limit_reached = False

        # STEP 1: Fetch homepage.

        try:

            homepage_response = self._fetch_html(
                base_url,
                base_url,
            )

            homepage = extract_page(
                html=homepage_response.text,
                url=homepage_response.url,
                competitor_name=competitor.name,
                category="homepage",
                keywords=competitor.keywords,
                status_code=homepage_response.status_code,
            )

            pages.append(homepage)

        except Exception as error:

            failures.append(
                CrawlFailure(
                    url=base_url,
                    error=f"{type(error).__name__}: {error}",
                )
            )

            return CrawlResult(
                competitor_name=competitor.name,
                pages_crawled=0,
                pages=[],
                failures=failures,
                started_at=started_at,
                completed_at=datetime.now(timezone.utc),
                discovery_complete=False,
            )

        # STEP 2: Discover pages and retain metadata.

        discovery = discover_pages_with_metadata(
            competitor=competitor,
            homepage_html=homepage_response.text,
            session=self.session,
            timeout=self.timeout,
        )

        discovered_pages = discovery["pages"]

        discovered_urls = discovery["discovered_urls"]
        sitemap_urls = discovery["sitemap_urls"]
        discovery_complete = discovery["discovery_complete"]
        discovery_errors = discovery["discovery_errors"]

        # STEP 3: Crawl discovered pages.

        visited_urls = {homepage_response.url.rstrip("/")}

        for index, (url, category) in enumerate(discovered_pages):

            if len(pages) >= self.max_pages:

                pages_limit_reached = True
                break

            normalized_url = url.rstrip("/")

            if normalized_url in visited_urls:
                continue

            visited_urls.add(normalized_url)

            try:

                response = self._fetch_html(
                    url,
                    base_url,
                )

                page = extract_page(
                    html=response.text,
                    url=response.url,
                    competitor_name=competitor.name,
                    category=category,
                    keywords=competitor.keywords,
                    status_code=response.status_code,
                )

                pages.append(page)

            except Exception as error:

                failures.append(
                    CrawlFailure(
                        url=url,
                        error=f"{type(error).__name__}: {error}",
                    )
                )

        # STEP 4: Return crawl results.

        return CrawlResult(
            competitor_name=competitor.name,
            pages_crawled=len(pages),
            pages=pages,
            failures=failures,
            started_at=started_at,
            completed_at=datetime.now(timezone.utc),
            discovered_urls=discovered_urls,
            sitemap_urls=sitemap_urls,
            discovery_complete=discovery_complete,
            pages_limit_reached=pages_limit_reached,
            discovery_errors=discovery_errors,
        )
