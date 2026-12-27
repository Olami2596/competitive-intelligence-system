from app.crawler.discovery import classify_page, is_same_site

from app.crawler.extractor import extract_page


def test_classify_pricing_page():

    result = classify_page("https://example.com/pricing")

    assert result == "pricing"


def test_classify_careers_page():

    result = classify_page("https://example.com/careers")

    assert result == "careers"


def test_classify_blog_page():

    result = classify_page("https://example.com/blog")

    assert result == "blog"


def test_same_site_validation():

    assert is_same_site("https://example.com/pricing", "https://example.com")

    assert is_same_site("https://blog.example.com", "https://example.com")

    assert not is_same_site("https://malicious-example.com", "https://example.com")


def test_content_extraction():

    html = """
    <html>
        <head>
            <title>Example Pricing</title>

            <meta
                name="description"
                content="Our pricing plans"
            >
        </head>

        <body>

            <nav>Navigation menu</nav>

            <main>

                <h1>Pricing</h1>

                <p>
                    Our Starter plan costs $19 per month.
                </p>

                <p>
                    Our Professional plan costs $49 per month.
                </p>

            </main>

            <script>
                console.log("Ignore this");
            </script>

        </body>
    </html>
    """

    result = extract_page(
        html=html,
        url="https://example.com/pricing",
        competitor_name="Example",
        category="pricing",
        keywords=["pricing", "Starter", "Enterprise"],
        status_code=200,
    )

    assert result.title == "Example Pricing"

    assert result.category == "pricing"

    assert "Pricing" in result.headings

    assert "Starter plan costs $19" in result.content

    assert "pricing" in result.keywords_found

    assert "Enterprise" not in result.keywords_found

    assert "Navigation menu" not in result.content

    assert "console.log" not in result.content
