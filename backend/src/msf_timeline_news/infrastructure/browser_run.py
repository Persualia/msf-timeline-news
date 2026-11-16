"""PageFetcher backed by Cloudflare Browser Run (``/browser-run/content``).

msf.es answers 403 to non-browser clients. We do not try to evade that: pages are rendered by
Cloudflare's hosted browser, politely spaced (Browser Run itself returns 429 below ~12 s).
"""

import asyncio
import time
from collections.abc import Awaitable, Callable
from http import HTTPStatus

import httpx2
from tenacity import (
    AsyncRetrying,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential,
)

from msf_timeline_news.domain.pages import PageFetchError

API_BASE_URL = "https://api.cloudflare.com/client/v4"


class _RetryableError(Exception):
    """Rate limiting, server errors and network failures: worth trying again later."""


class Throttle:
    """Guarantees a minimum interval between the start of consecutive calls."""

    def __init__(
        self,
        min_interval: float,
        *,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self._min_interval = min_interval
        self._sleep = sleep
        self._monotonic = monotonic
        self._last: float | None = None

    async def wait(self) -> None:
        if self._last is not None:
            remaining = self._min_interval - (self._monotonic() - self._last)
            if remaining > 0:
                await self._sleep(remaining)
        self._last = self._monotonic()


class BrowserRunPageFetcher:
    def __init__(
        self,
        *,
        client: httpx2.AsyncClient,
        account_id: str,
        api_token: str,
        throttle: Throttle,
        max_attempts: int = 4,
        backoff_min: float = 15,
        backoff_max: float = 120,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._client = client
        self._endpoint = f"{API_BASE_URL}/accounts/{account_id}/browser-run/content"
        self._headers = {"Authorization": f"Bearer {api_token}"}
        self._throttle = throttle
        self._retrying = AsyncRetrying(
            retry=retry_if_exception(lambda exc: isinstance(exc, _RetryableError)),
            stop=stop_after_attempt(max_attempts),
            wait=wait_exponential(min=backoff_min, max=backoff_max),
            sleep=sleep,
            reraise=True,
        )

    async def fetch(self, url: str) -> str:
        try:
            return await self._retrying(self._fetch_once, url)
        except _RetryableError as exc:
            raise PageFetchError(f"{url}: {exc}") from exc

    async def _fetch_once(self, url: str) -> str:
        await self._throttle.wait()
        try:
            response = await self._client.post(
                self._endpoint, json={"url": url}, headers=self._headers
            )
        except httpx2.TransportError as exc:
            raise _RetryableError(f"network error: {exc!r}") from exc

        if (
            response.status_code == HTTPStatus.TOO_MANY_REQUESTS
            or response.status_code >= HTTPStatus.INTERNAL_SERVER_ERROR
        ):
            raise _RetryableError(f"Browser Run HTTP {response.status_code}")
        try:
            body = response.json()
        except ValueError:
            body = None
        if not response.is_success or not isinstance(body, dict) or not body.get("success"):
            errors = body.get("errors") if isinstance(body, dict) else response.text[:200]
            raise PageFetchError(f"{url}: Browser Run HTTP {response.status_code}: {errors}")
        result = body.get("result")
        if not isinstance(result, str) or not result.strip():
            raise PageFetchError(f"{url}: Browser Run returned no HTML")
        return result
