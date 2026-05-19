"""Async HTTP client with retries and rate-limit handling."""

from __future__ import annotations

import asyncio
import logging
import random
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator

import aiohttp

from config import Settings

logger = logging.getLogger(__name__)


class HttpClient:
    def __init__(self, session: aiohttp.ClientSession, settings: Settings) -> None:
        self._session = session
        self._settings = settings

    async def get_json(
        self,
        url: str,
        *,
        params: dict[str, str | int | float] | None = None,
        headers: dict[str, str] | None = None,
    ) -> Any:
        delay = self._settings.retry_base_delay_sec
        last_error: Exception | None = None
        for attempt in range(1, self._settings.max_retries + 1):
            try:
                async with self._session.get(url, params=params, headers=headers) as resp:
                    if resp.status == 429:
                        ra = resp.headers.get("Retry-After")
                        wait = float(ra) if ra else delay
                        await asyncio.sleep(wait)
                        raise aiohttp.ClientError("rate limited")
                    if resp.status == 418:
                        await asyncio.sleep(self._settings.retry_max_delay_sec)
                        raise aiohttp.ClientError("IP banned")
                    if resp.status >= 400:
                        text = await resp.text()
                        raise aiohttp.ClientResponseError(
                            resp.request_info,
                            resp.history,
                            status=resp.status,
                            message=text[:400],
                            headers=resp.headers,
                        )
                    return await resp.json(content_type=None)
            except Exception as exc:
                last_error = exc
                if attempt < self._settings.max_retries:
                    sleep_for = delay * (0.5 + random.random())
                    await asyncio.sleep(sleep_for)
                    delay = min(delay * 2, self._settings.retry_max_delay_sec)
        raise RuntimeError(f"GET failed: {url}") from last_error


@asynccontextmanager
async def create_http_client(settings: Settings) -> AsyncIterator[HttpClient]:
    timeout = aiohttp.ClientTimeout(total=settings.http_timeout_sec)
    connector = aiohttp.TCPConnector(
        limit=100,
        limit_per_host=25,
        ttl_dns_cache=300,
        enable_cleanup_closed=True,
    )
    session = aiohttp.ClientSession(connector=connector, timeout=timeout, raise_for_status=False)
    try:
        yield HttpClient(session, settings)
    finally:
        await session.close()
