import argparse

import iranilink
import londoniha
from db import counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=None, help="Only scrape the first N businesses per site (testing)")
    parser.add_argument("--delay", type=float, default=1.5, help="Seconds between requests")
    parser.add_argument("--source", choices=["iranilink", "londoniha", "all"], default="all")
    args = parser.parse_args()

    if args.source in ("iranilink", "all"):
        iranilink.scrape(limit=args.limit, delay=args.delay)
    if args.source in ("londoniha", "all"):
        londoniha.scrape(limit=args.limit, delay=args.delay)

    print(counts())
