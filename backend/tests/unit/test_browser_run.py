import json
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field

import httpx2
import pytest

from msf_timeline_news.domain.pages import PageFetchError
from msf_timeline_news.infrastructure.browser_run import BrowserRunPageFetcher, Throttle

URL = "https://www.msf.es/noticia/a"
ENDPOINT = "https://api.cloudflare.com/client/v4/accounts/acc-1/browser-run/content"

Handler = Callable[[httpx2.Request], httpx2.Response]


@dataclass
class FakeTime:
    """Monotonic clock whose ``sleep`` advances time instantly and records the delays."""

    now: float = 1000.0
    sleeps: list[float] = field(default_factory=list)

    def monotonic(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


def ok(html: str = "<html>ok</html>") -> httpx2.Response:
    return httpx2.Response(200, json={"success": True, "result": html})


def responses(*items: httpx2.Response | Exception) -> Handler:
    queue: Iterator[httpx2.Response | Exception] = iter(items)

    def handler(_: httpx2.Request) -> httpx2.Response:
        item = next(queue)
        if isinstance(item, Exception):
            raise item
        return item

    return handler


@pytest.fixture
def time() -> FakeTime:
    return FakeTime()


@pytest.fixture
def make_fetcher(time: FakeTime) -> Callable[[Handler], BrowserRunPageFetcher]:
    def build(handler: Handler) -> BrowserRunPageFetcher:
        return BrowserRunPageFetcher(
            client=httpx2.AsyncClient(transport=httpx2.MockTransport(handler)),
            account_id="acc-1",
            api_token="secret",
            throttle=Throttle(12, sleep=time.sleep, monotonic=time.monotonic),
            max_attempts=3,
            backoff_min=15,
            backoff_max=60,
            sleep=time.sleep,
        )

    return build


async def test_posts_the_url_to_browser_run_and_returns_the_html(
    make_fetcher: Callable[[Handler], BrowserRunPageFetcher],
) -> None:
    requests: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        return ok("<html>noticia</html>")

    html = await make_fetcher(handler).fetch(URL)

    assert html == "<html>noticia</html>"
    [request] = requests
    assert request.method == "POST"
    assert str(request.url) == ENDPOINT
    assert request.headers["Authorization"] == "Bearer secret"
    assert json.loads(request.content) == {"url": URL}


async def test_spaces_consecutive_requests(
    make_fetcher: Callable[[Handler], BrowserRunPageFetcher], time: FakeTime
) -> None:
    fetcher = make_fetcher(lambda _: ok())

    await fetcher.fetch(URL)
    time.now += 5
    await fetcher.fetch(URL)

    assert time.sleeps == [7]


async def test_retries_rate_limits_and_server_errors_with_backoff(
    make_fetcher: Callable[[Handler], BrowserRunPageFetcher], time: FakeTime
) -> None:
    fetcher = make_fetcher(responses(httpx2.Response(429), httpx2.Response(503), ok("<p/>")))

    assert await fetcher.fetch(URL) == "<p/>"
    backoffs = [delay for delay in time.sleeps if delay >= 15]
    assert len(backoffs) == 2


async def test_retries_network_errors(
    make_fetcher: Callable[[Handler], BrowserRunPageFetcher],
) -> None:
    fetcher = make_fetcher(responses(httpx2.ConnectError("down"), ok("<p/>")))

    assert await fetcher.fetch(URL) == "<p/>"


async def test_gives_up_after_max_attempts(
    make_fetcher: Callable[[Handler], BrowserRunPageFetcher],
) -> None:
    fetcher = make_fetcher(lambda _: httpx2.Response(429))

    with pytest.raises(PageFetchError, match="HTTP 429"):
        await fetcher.fetch(URL)


@pytest.mark.parametrize(
    "response",
    [
        httpx2.Response(400, json={"success": False, "errors": [{"message": "bad url"}]}),
        httpx2.Response(200, json={"success": False, "errors": [{"message": "timeout"}]}),
        httpx2.Response(200, json={"success": True, "result": ""}),
        httpx2.Response(200, text="not json"),
    ],
)
async def test_does_not_retry_client_errors_or_unsuccessful_renders(
    make_fetcher: Callable[[Handler], BrowserRunPageFetcher], response: httpx2.Response
) -> None:
    calls: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        calls.append(request)
        return response

    with pytest.raises(PageFetchError):
        await make_fetcher(handler).fetch(URL)
    assert len(calls) == 1
