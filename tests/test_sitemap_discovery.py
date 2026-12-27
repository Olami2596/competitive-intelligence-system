from app.crawler.discovery import (
    extract_robots_sitemaps,
    extract_sitemap_inventory,
)

BASE_URL = "https://example.com"


class FakeResponse:

    def __init__(
        self,
        content=b"",
        text="",
        status_code=200,
    ):
        self.content = content
        self.text = text
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            raise Exception(f"HTTP {self.status_code}")


class FakeSession:

    def __init__(self, responses):
        self.responses = responses
        self.requested_urls = []

    def get(self, url, timeout=15):
        self.requested_urls.append(url)

        if url not in self.responses:
            return FakeResponse(status_code=404)

        return self.responses[url]


def xml_response(content):
    return FakeResponse(content=content.encode("utf-8"))


def test_extract_sitemap_from_robots_txt():

    session = FakeSession(
        {
            "https://example.com/robots.txt": FakeResponse(
                text=(
                    "User-agent: *\n"
                    "Disallow: /private/\n"
                    "Sitemap: https://example.com/custom-sitemap.xml\n"
                )
            )
        }
    )

    urls, errors = extract_robots_sitemaps(
        session,
        BASE_URL,
    )

    assert urls == ["https://example.com/custom-sitemap.xml"]
    assert errors == []


def test_fallback_sitemap_location_is_used():

    sitemap = """
    <urlset>
        <url>
            <loc>https://example.com/pricing</loc>
        </url>
        <url>
            <loc>https://example.com/products</loc>
        </url>
    </urlset>
    """

    session = FakeSession(
        {
            "https://example.com/robots.txt": FakeResponse(status_code=404),
            "https://example.com/sitemap.xml": xml_response(sitemap),
        }
    )

    urls, complete, errors = extract_sitemap_inventory(
        session,
        BASE_URL,
    )

    assert urls == [
        "https://example.com/pricing",
        "https://example.com/products",
    ]
    assert complete is True
    assert errors == []


def test_nested_sitemap_index_is_processed():

    sitemap_index = """
    <sitemapindex>
        <sitemap>
            <loc>https://example.com/products-sitemap.xml</loc>
        </sitemap>
        <sitemap>
            <loc>https://example.com/blog-sitemap.xml</loc>
        </sitemap>
    </sitemapindex>
    """

    products_sitemap = """
    <urlset>
        <url>
            <loc>https://example.com/products</loc>
        </url>
    </urlset>
    """

    blog_sitemap = """
    <urlset>
        <url>
            <loc>https://example.com/blog</loc>
        </url>
    </urlset>
    """

    session = FakeSession(
        {
            "https://example.com/robots.txt": FakeResponse(
                text=("Sitemap: https://example.com/sitemap-index.xml")
            ),
            "https://example.com/sitemap-index.xml": xml_response(sitemap_index),
            "https://example.com/products-sitemap.xml": xml_response(products_sitemap),
            "https://example.com/blog-sitemap.xml": xml_response(blog_sitemap),
        }
    )

    urls, complete, errors = extract_sitemap_inventory(
        session,
        BASE_URL,
    )

    assert set(urls) == {
        "https://example.com/products",
        "https://example.com/blog",
    }
    assert complete is True
    assert errors == []


def test_failed_declared_sitemap_means_incomplete():

    session = FakeSession(
        {
            "https://example.com/robots.txt": FakeResponse(
                text=("Sitemap: https://example.com/sitemap.xml")
            ),
            "https://example.com/sitemap.xml": FakeResponse(status_code=500),
        }
    )

    urls, complete, errors = extract_sitemap_inventory(
        session,
        BASE_URL,
    )

    assert urls == []
    assert complete is False
    assert len(errors) >= 1


def test_no_available_sitemap_means_incomplete():

    session = FakeSession(
        {
            "https://example.com/robots.txt": FakeResponse(status_code=404),
        }
    )

    urls, complete, errors = extract_sitemap_inventory(
        session,
        BASE_URL,
    )

    assert urls == []
    assert complete is False
    assert errors
