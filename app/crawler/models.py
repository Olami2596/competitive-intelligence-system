from datetime import datetime, timezone

from pydantic import BaseModel, Field, HttpUrl


class CompetitorConfig(BaseModel):
    name: str
    base_url: HttpUrl
    keywords: list[str] = Field(default_factory=list)
    pages: dict[str, list[HttpUrl]] = Field(default_factory=dict)


class CrawledPage(BaseModel):
    competitor_name: str
    url: str
    category: str

    title: str | None = None
    description: str | None = None

    headings: list[str] = Field(default_factory=list)
    content: str = ""

    keywords_found: list[str] = Field(default_factory=list)

    status_code: int
    crawled_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class CrawlFailure(BaseModel):
    url: str
    error: str


class CrawlResult(BaseModel):
    competitor_name: str

    pages_crawled: int = 0
    pages: list[CrawledPage] = Field(default_factory=list)
    failures: list[CrawlFailure] = Field(default_factory=list)

    started_at: datetime
    completed_at: datetime

    # Discovery metadata
    discovered_urls: list[str] = Field(default_factory=list)
    sitemap_urls: list[str] = Field(default_factory=list)
    discovery_complete: bool = False

    # Indicates whether the crawler exhausted its page allowance
    pages_limit_reached: bool = False

    discovery_errors: list[str] = Field(default_factory=list)
