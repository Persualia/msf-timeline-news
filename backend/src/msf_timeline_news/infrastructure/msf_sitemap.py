"""NewsUrlSource reading msf.es' Drupal simple_sitemap (``/sitemap.xml`` + ``?page=N``).

The paginated listing (``/actualidad?page=``) does not paginate when rendered remotely, so the
sitemap is the reliable way to enumerate every news page. Its ``lastmod`` is the last edit, not
the publication date, so it is deliberately ignored.

The sitemap is downloaded through the same PageFetcher as the news (msf.es blocks plain HTTP
clients). A browser may wrap the XML in its XML viewer, so ``<loc>`` values are extracted with a
pattern that works on both the raw XML and the rendered viewer markup.
"""

import html
import re

from msf_timeline_news.application.ports import PageFetcher

SITEMAP_INDEX_URL = "https://www.msf.es/sitemap.xml"
NEWS_PATH = "/noticia/"

_LOC = re.compile(r"<loc>\s*([^<\s]+)\s*</loc>")
_SITEMAP_INDEX = re.compile(r"<sitemapindex\b")


class MsfSitemapNewsUrlSource:
    def __init__(self, *, fetcher: PageFetcher, index_url: str = SITEMAP_INDEX_URL) -> None:
        self._fetcher = fetcher
        self._index_url = index_url

    async def news_urls(self) -> list[str]:
        index = await self._fetcher.fetch(self._index_url)
        if _SITEMAP_INDEX.search(index):
            sitemaps = [await self._fetcher.fetch(url) for url in _locations(index)]
        else:
            sitemaps = [index]
        urls = (url for sitemap in sitemaps for url in _locations(sitemap))
        return list(dict.fromkeys(url for url in urls if NEWS_PATH in url))


def _locations(xml: str) -> list[str]:
    return [html.unescape(match) for match in _LOC.findall(xml)]
