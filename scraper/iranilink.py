"""Scraper for https://iranilink.co.uk/directory

Discovers business detail pages from the site's sitemap.xml, then visits
each page to read its schema.org JSON-LD block (name/phone/address/geo) plus
the on-page contact widget (website link, Cloudflare-obfuscated email).
"""
import argparse
import json
import re
from urllib.parse import urlparse

from bs4 import BeautifulSoup

from common import RateLimitedSession, log
from db import init_db, upsert_business

BASE = "https://iranilink.co.uk"
SITEMAP_URL = f"{BASE}/sitemap.xml"

# /directory/{city}/{category}/{subcategory}/{slug}
BUSINESS_URL_RE = re.compile(
    r"^https://iranilink\.co\.uk/directory/[^/]+/[^/]+/[^/]+/[^/]+$"
)

NON_WEBSITE_DOMAINS = (
    "iranilink.co.uk", "facebook.com", "instagram.com", "twitter.com", "x.com",
    "linkedin.com", "tiktok.com", "youtube.com", "wa.me", "whatsapp.com",
    "google.com/maps", "g.page",
)


def decode_cf_email(cfemail: str) -> str:
    r = int(cfemail[:2], 16)
    return "".join(
        chr(int(cfemail[i:i + 2], 16) ^ r) for i in range(2, len(cfemail), 2)
    )


def discover_business_urls(session: RateLimitedSession) -> list[str]:
    resp = session.get(SITEMAP_URL)
    locs = re.findall(r"<loc>(.*?)</loc>", resp.text)
    urls = sorted(set(u for u in locs if BUSINESS_URL_RE.match(u)))
    log.info(f"iranilink: found {len(urls)} business URLs in sitemap")
    return urls


def parse_detail_page(html: str, url: str) -> dict:
    soup = BeautifulSoup(html, "lxml")

    record = {"source": "iranilink", "external_url": url}

    path_parts = urlparse(url).path.strip("/").split("/")
    # ["directory", city, category, subcategory, slug]
    if len(path_parts) >= 5:
        record["city"] = path_parts[1].replace("-", " ").title()
        record["category"] = path_parts[2].replace("-", " ").title()
        record["subcategory"] = path_parts[3].replace("-", " ").title()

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
        record["name"] = ld_json.get("name")
        record["phone"] = ld_json.get("telephone") or None
        address = ld_json.get("address", {})
        record["address"] = address.get("streetAddress")
        record["postcode"] = address.get("postalCode")
        record["country"] = address.get("addressCountry")
        if address.get("addressLocality"):
            record["city"] = address["addressLocality"]
        geo = ld_json.get("geo", {})
        record["latitude"] = geo.get("latitude")
        record["longitude"] = geo.get("longitude")
        rating = ld_json.get("aggregateRating", {})
        record["rating"] = rating.get("ratingValue")
        record["review_count"] = rating.get("reviewCount")

    if not record.get("name"):
        title = soup.find("h1")
        record["name"] = title.get_text(strip=True) if title else url

    cf_span = soup.select_one("span.__cf_email__")
    if cf_span and cf_span.get("data-cfemail"):
        try:
            record["email"] = decode_cf_email(cf_span["data-cfemail"])
        except ValueError:
            pass

    for link in soup.select('a[target="_blank"][href^="http"]'):
        href = link["href"]
        if not any(domain in href for domain in NON_WEBSITE_DOMAINS):
            record["website"] = href
            break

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
            log.info(f"iranilink [{i}/{len(urls)}] saved: {record.get('name')}")
        except Exception as exc:
            log.error(f"iranilink: failed on {url}: {exc}")
    log.info(f"iranilink: done, saved {saved}/{len(urls)} businesses")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=None, help="Only scrape the first N businesses (testing)")
    parser.add_argument("--delay", type=float, default=1.5, help="Seconds between requests")
    args = parser.parse_args()
    scrape(limit=args.limit, delay=args.delay)
