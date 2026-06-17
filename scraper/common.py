import time
import logging

import requests

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36 "
    "BusinessDirectoryScraper/1.0 (+contact: info@cybercina.co.uk)"
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("scraper")


class RateLimitedSession:
    """requests.Session wrapper that sleeps between calls and retries on
    transient failures, so we don't hammer either site."""

    def __init__(self, delay_seconds: float = 1.5, max_retries: int = 3):
        self.delay_seconds = delay_seconds
        self.max_retries = max_retries
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": USER_AGENT})
        self._last_request = 0.0

    def get(self, url: str, **kwargs) -> requests.Response:
        elapsed = time.time() - self._last_request
        if elapsed < self.delay_seconds:
            time.sleep(self.delay_seconds - elapsed)

        last_exc = None
        for attempt in range(1, self.max_retries + 1):
            try:
                resp = self.session.get(url, timeout=20, **kwargs)
                self._last_request = time.time()
                if resp.status_code == 429:
                    wait = 5 * attempt
                    log.warning(f"429 rate limited on {url}, backing off {wait}s")
                    time.sleep(wait)
                    continue
                resp.raise_for_status()
                return resp
            except requests.RequestException as exc:
                last_exc = exc
                log.warning(f"Request failed ({attempt}/{self.max_retries}) for {url}: {exc}")
                time.sleep(2 * attempt)
        raise last_exc
