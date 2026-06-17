"""Scraper for https://londoniha.com/listings

Paginates the listings index to collect every business detail URL, then
visits each page to read its schema.org JSON-LD block (address/geo) plus the
on-page contact widget, which exposes the real phone/email in
`data-number`/`data-email` attributes (the visible text is masked with
asterisks, but the attributes carry the unmasked values).
"""
import argparse
import json
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from common import RateLimitedSession, log
from db import init_db, upsert_business

BASE = "https://londoniha.com"
LISTINGS_URL = f"{BASE}/listings"

LISTING_HREF_RE = re.compile(r"^https://londoniha\.com/listings/[^/?]+/\d+$")

SOCIAL_DOMAINS = (
    "facebook.com", "instagram.com", "twitter.com", "x.com", "linkedin.com",
    "tiktok.com", "youtube.com", "wa.me", "whatsapp.com", "londoniha.com",
)


def find_last_page(soup: BeautifulSoup) -> int:
    pages = [1]
    for link in soup.select("a[href*='page=']"):
        m = re.search(r"page=(\d+)", link["href"])
        if m:
            pages.append(int(m.group(1)))
    return max(pages)


def discover_business_urls(session: RateLimitedSession) -> list[str]:
    resp = session.get(LISTINGS_URL)
    soup = BeautifulSoup(resp.text, "lxml")
    last_page = find_last_page(soup)
    log.info(f"londoniha: found {last_page} listing pages")

    urls: set[str] = set()
    urls.update(a["href"] for a in soup.select("a[href]") if LISTING_HREF_RE.match(a["href"]))

    for page in range(2, last_page + 1):
        resp = session.get(LISTINGS_URL, params={"page": page})
        page_soup = BeautifulSoup(resp.text, "lxml")
        found = [a["href"] for a in page_soup.select("a[href]") if LISTING_HREF_RE.match(a["href"])]
        urls.update(found)
        log.info(f"londoniha: page {page}/{last_page} -> {len(found)} listings (total {len(urls)})")

    return sorted(urls)


def parse_detail_page(html: str, url: str) -> dict:
    soup = BeautifulSoup(html, "lxml")
    record = {"source": "londoniha", "external_url": url, "city": "London"}

    title = soup.select_one("h2.product-title, h1.product-title")
    record["name"] = title.get_text(strip=True) if title else url

    category_links = soup.select("ul.info-list a.product-category")
    if category_links:
        record["category"] = category_links[0].get_text(strip=True).replace("در لندن", "").strip()
    if len(category_links) > 1:
        record["subcategory"] = category_links[1].get_text(strip=True).replace("در لندن", "").strip()

    ld_json = None
    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        try:
            data = json.loads(script.string or "")
        except (ValueError, TypeError):
            continue
        if isinstance(data, dict) and "address" in data:
            ld_json = data
            break

    if ld_json:
        address = ld_json.get("address", {})
        record["address"] = address.get("streetAddress")
        record["postcode"] = address.get("postalCode")
        record["country"] = address.get("addressCountry")
        if address.get("addressLocality"):
            record["city"] = address["addressLocality"]
        geo = ld_json.get("geo", {})
        record["latitude"] = geo.get("latitude")
        record["longitude"] = geo.get("longitude")
        for same_as in ld_json.get("sameAs", []):
            if not any(d in same_as for d in SOCIAL_DOMAINS):
                record["website"] = same_as
                break

    phone_link = soup.select_one("a[data-number]")
    if phone_link and phone_link.get("data-number"):
        record["phone"] = phone_link["data-number"]

    email_link = soup.select_one("a[data-email]")
    if email_link and email_link.get("data-email"):
        record["email"] = email_link["data-email"]

    return record


def scrape(limit: int | None = None, delay: float = 1.5):
    init_db()
    session = RateLimitedSession(delay_seconds=delay)
    urls = discover_business_urls(session)
    if limit:
        urls = urls[:limit]

    saved = 0
    for i, url in enumerate(urls, 1):
        try:
            resp = session.get(url)
            record = parse_detail_page(resp.text, url)
            upsert_business(record)
            saved += 1
            log.info(f"londoniha [{i}/{len(urls)}] saved: {record.get('name')}")
        except Exception as exc:
            log.error(f"londoniha: failed on {url}: {exc}")
    log.info(f"londoniha: done, saved {saved}/{len(urls)} businesses")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=None, help="Only scrape the first N businesses (testing)")
    parser.add_argument("--delay", type=float, default=1.5, help="Seconds between requests")
    args = parser.parse_args()
    scrape(limit=args.limit, delay=args.delay)
