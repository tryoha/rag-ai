import hashlib
import logging
from dataclasses import dataclass
from urllib import robotparser

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from app.core.config import settings
from app.services.url_utils import should_skip_url

logger = logging.getLogger(__name__)


class CrawlError(Exception):
    pass


class CrawlRetryableError(CrawlError):
    pass


@dataclass
class CrawlResult:
    final_url: str
    status_code: int
    content_type: str | None
    html: str
    content_hash: str


class RobotsCache:
    def __init__(self) -> None:
        self._cache: dict[str, robotparser.RobotFileParser] = {}

    async def can_fetch(self, client: httpx.AsyncClient, url: str, user_agent: str) -> bool:
        from urllib.parse import urlparse

        parsed = urlparse(url)
        if not parsed.scheme or not parsed.netloc:
            return False

        robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
        parser = self._cache.get(robots_url)

        if parser is None:
            parser = robotparser.RobotFileParser()
            try:
                response = await client.get(robots_url, follow_redirects=True)
                if response.status_code == 200:
                    parser.parse(response.text.splitlines())
                else:
                    parser.parse([])
            except Exception:
                parser.parse([])
            self._cache[robots_url] = parser

        return parser.can_fetch(user_agent, url)


class AsyncCrawler:
    def __init__(self) -> None:
        self.timeout = httpx.Timeout(settings.crawler_timeout)
        self.user_agent = settings.crawler_user_agent
        self.max_bytes = settings.crawler_max_bytes
        self.robots_cache = RobotsCache()

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=8),
        retry=retry_if_exception_type((httpx.HTTPError, CrawlRetryableError)),
        reraise=True,
    )
    async def fetch(self, url: str) -> CrawlResult:
        if should_skip_url(url):
            raise CrawlError(f"Skipped unsupported URL: {url}")

        headers = {
            "User-Agent": self.user_agent,
            "Accept": "text/html,application/xhtml+xml",
            "Accept-Language": "ru,en;q=0.8",
        }

        async with httpx.AsyncClient(
            timeout=self.timeout,
            follow_redirects=True,
            max_redirects=settings.crawler_max_redirects,
            headers=headers,
            verify=getattr(settings, "crawler_verify_ssl", True),
        ) as client:
            if settings.crawler_respect_robots:
                allowed = await self.robots_cache.can_fetch(client, url, self.user_agent)
                if not allowed:
                    raise CrawlError(f"Blocked by robots.txt: {url}")

            response = await client.get(url)

            if response.status_code in {429, 500, 502, 503, 504}:
                raise CrawlRetryableError(
                    f"HTTP {response.status_code} for {url}")

            if response.status_code >= 400:
                raise CrawlError(f"HTTP {response.status_code} for {url}")

            content_type = response.headers.get("content-type", "").lower()

            if "text/html" not in content_type and "application/xhtml+xml" not in content_type:
                raise CrawlError(
                    f"Unsupported content-type: {content_type} for {url}")

            content_bytes = response.content[: self.max_bytes + 1]
            if len(content_bytes) > self.max_bytes:
                raise CrawlError(
                    f"Document too large: {len(content_bytes)} bytes for {url}")

            try:
                html = response.text
            except UnicodeDecodeError:
                html = response.content.decode("utf-8", errors="replace")

            html = html.strip()
            if not html:
                raise CrawlError(f"Empty HTML response for {url}")

            content_hash = hashlib.sha256(html.encode(
                "utf-8", errors="ignore")).hexdigest()

            return CrawlResult(
                final_url=str(response.url),
                status_code=response.status_code,
                content_type=content_type,
                html=html,
                content_hash=content_hash,
            )
