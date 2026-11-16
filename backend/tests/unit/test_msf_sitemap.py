from msf_timeline_news.infrastructure.msf_sitemap import MsfSitemapNewsUrlSource
from tests.fakes import StubFetcher

INDEX = "https://www.msf.es/sitemap.xml"


def sitemap_index(*pages: str) -> str:
    entries = "".join(f"<sitemap><loc>{page}</loc></sitemap>" for page in pages)
    return f'<?xml version="1.0"?><sitemapindex xmlns="x">{entries}</sitemapindex>'


def urlset(*urls: str) -> str:
    entries = "".join(
        f"<url>\n  <loc>{url}</loc>\n  <lastmod>2015-10-27T13:00:11+01:00</lastmod>\n</url>"
        for url in urls
    )
    return f'<urlset xmlns="x">{entries}</urlset>'


async def test_reads_every_sitemap_page_and_keeps_only_news() -> None:
    page1, page2 = f"{INDEX}?page=1", f"{INDEX}?page=2"
    fetcher = StubFetcher(
        pages={
            INDEX: sitemap_index(page1, page2),
            page1: urlset("https://www.msf.es/noticia/a", "https://www.msf.es/proyecto/x"),
            page2: urlset("https://www.msf.es/noticia/b", "https://www.msf.es/noticia/a"),
        }
    )

    urls = await MsfSitemapNewsUrlSource(fetcher=fetcher).news_urls()

    assert urls == ["https://www.msf.es/noticia/a", "https://www.msf.es/noticia/b"]
    assert fetcher.requested == [INDEX, page1, page2]


async def test_accepts_a_single_urlset_and_unescapes_entities() -> None:
    fetcher = StubFetcher(pages={INDEX: urlset("https://www.msf.es/noticia/a?x=1&amp;y=2")})

    urls = await MsfSitemapNewsUrlSource(fetcher=fetcher).news_urls()

    assert urls == ["https://www.msf.es/noticia/a?x=1&y=2"]


async def test_understands_the_browser_xml_viewer_wrapper() -> None:
    # What a headless Chrome returns for an XML document: the source inside a viewer <div>.
    rendered = (
        '<html><head><style id="xml-viewer-style">div.header {}</style></head><body>'
        f'<div id="webkit-xml-viewer-source-xml">{urlset("https://www.msf.es/noticia/a")}</div>'
        "</body></html>"
    )
    fetcher = StubFetcher(pages={INDEX: rendered})

    assert await MsfSitemapNewsUrlSource(fetcher=fetcher).news_urls() == [
        "https://www.msf.es/noticia/a"
    ]
