"""
Slickdeals: deals that shoppers post, found through Slickdeals' public RSS search feed.

No account or key needed. Prices come from the deal's title as the person who
posted it wrote it, so they are labelled "posted on Slickdeals", not checked
against the store.

Note: Slickdeals' robots.txt asks apps not to use its search feed. The app's
owner decided to use it anyway (2026-12-24). The connector still identifies
itself honestly, searches slowly, and stops as soon as Slickdeals refuses.
"""

from __future__ import annotations

import html
import re
import time
from datetime import datetime
import urllib.parse
import xml.etree.ElementTree as ET

from . import http
from .base import STATUS_TESTED, RetailerConnector, RetailerError, RetailerOffer

FEED = "https://slickdeals.net/newsearch.php?q={q}&searcharea=deals&searchin=first&rss=1"
_NUM = r"(\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?)"
_PRICE = re.compile(r"\$\s?" + _NUM)
_WAS = re.compile(r"(?:reg\.?|regular(?:ly)?|was|list(?: price)?|orig(?:inal(?:ly)?)?|msrp|retail)"
                  r"\s*[:\-]?\s*\$\s?" + _NUM, re.I)
_STORE = re.compile(r"\s(?:at|@|from|via)\s+([A-Z][\w&'.\- ]{1,30}?)\s*(?:$|[,(\[]|\s-\s|\s\+)")
_FREE_SHIP = re.compile(r"free (?:s&h|shipping|ship)", re.I)
_TAGS = re.compile(r"<[^>]+>")
_STORE_SLUG = re.compile(r'data-store-slug="([a-z0-9\-]+)"')
_IMAGE = re.compile(r'<img[^>]+src="(https://[^"]+)"')
CONTENT = "{http://purl.org/rss/1.0/modules/content/}encoded"
STORE_NAMES = {"amazon": "Amazon", "walmart": "Walmart", "target": "Target", "best-buy": "Best Buy",
               "sams-club": "Sam's Club", "costco": "Costco", "ebay": "eBay", "home-depot": "Home Depot",
               "lowes": "Lowe's", "petsmart": "PetSmart", "petco": "Petco", "chewy": "Chewy", "woot": "Woot",
               "newegg": "Newegg", "kohls": "Kohl's", "macys": "Macy's", "cvs": "CVS", "walgreens": "Walgreens",
               "bjs-wholesale-club": "BJ's", "kroger": "Kroger", "staples": "Staples", "dell": "Dell"}


def store_name(slug: str) -> str:
    return STORE_NAMES.get(slug) or slug.replace("-", " ").title()


_LEAD_PRICE = re.compile(r"^\s*(?:\$\s?" + _NUM + r"\*?(?:\s*(?:or less|each|/ea))?\s*(?:[|:\-–]\s*)?)+", re.I)
_LEAD_JUNK = re.compile(r"^(?:(?:YMMV|B&M|Pick ?up|S&S|Clip|Q|AMZ|w/|and|\+|or less|Prime|Members?)\s+)+", re.I)


def clean_title(title: str, store: str = "", slug: str = "") -> str:
    """Make a readable product name: drop the leading price and store, which the app shows separately."""
    name = _LEAD_PRICE.sub("", title).strip()
    stores = {store, store.replace("'", ""), slug.replace("-", " ")} - {""}
    for _ in range(2):
        name = _LEAD_JUNK.sub("", name).strip()
        for st in sorted(stores, key=len, reverse=True):
            if name.lower().startswith(st.lower() + " "):
                name = name[len(st):].strip(" :-|")
    name = name.strip(" :-|")
    return (name[0].upper() + name[1:]) if len(name) >= 8 else title


def clean_link(link: str) -> str:
    """Drop Slickdeals' tracking tags (utm_…) from the deal link."""
    parts = urllib.parse.urlsplit(link)
    query = [(k, v) for k, v in urllib.parse.parse_qsl(parts.query) if not k.startswith("utm_")]
    return urllib.parse.urlunsplit(parts._replace(query=urllib.parse.urlencode(query)))


def _money(text: str) -> float:
    return float(text.replace(",", ""))


def parse_feed(xml_bytes: bytes, max_results: int = 25) -> list[RetailerOffer]:
    """Turn the RSS feed into offers. Items without a clear price are skipped, never guessed."""
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError as exc:
        raise RetailerError("Slickdeals sent something that isn't a deal feed") from exc
    offers = []
    for item in root.iter("item"):
        title = html.unescape((item.findtext("title") or "").strip())
        link = (item.findtext("link") or "").strip()
        content = item.findtext(CONTENT) or ""
        desc = html.unescape(_TAGS.sub(" ", (item.findtext("description") or "") + " " + content))
        prices = _PRICE.findall(title)
        if not title or not link or not prices:
            continue
        was = _WAS.search(title) or _WAS.search(desc)
        reference = _money(was.group(1)) if was else None
        now_candidates = [_money(p) for p in prices if not was or _money(p) != reference]
        if not now_candidates:
            continue
        price = now_candidates[0]
        if reference is not None and reference <= price:
            reference = None
        slug = _STORE_SLUG.search(content)
        store = _STORE.search(title)
        image = _IMAGE.search(content)
        link = clean_link(link)
        retailer = store_name(slug.group(1)) if slug else (store.group(1).strip() if store else "Slickdeals")
        offers.append(RetailerOffer(
            name=clean_title(title, retailer, slug.group(1) if slug else ""), price=price, url=link,
            retailer=retailer,
            image_url=image.group(1) if image else "",
            reference_price=reference,
            shipping=0.0 if _FREE_SHIP.search(title + " " + desc) else None,
            retailer_product_id=(item.findtext("guid") or link).strip(),
            quantity_text=title,
        ))
        if len(offers) >= max_results:
            break
    return offers


_META = re.compile(r'<meta class="swiftype" name="([A-Za-z_]+)" data-type="[a-z]+" content="([^"]*)"')
_QUOTED = {k: re.compile(r'"%s":"(\d+(?:\.\d{1,2})?)"' % k) for k in ("finalPrice", "listPrice")}


def apply_deal_page(offer: RetailerOffer, page: str) -> RetailerOffer:
    """
    Fill in what only the deal's own page says: whether it has ended, the list price,
    the exact deal price, votes, brand, category and when it was posted.
    """
    meta = {k: html.unescape(v).strip() for k, v in _META.findall(page)}
    offer.expired = meta.get("expired", "").lower() == "yes"
    final = _QUOTED["finalPrice"].search(page)
    listed = _QUOTED["listPrice"].search(page)
    if final:
        offer.price = float(final.group(1))
    if listed and float(listed.group(1)) > offer.price:
        offer.reference_price = float(listed.group(1))
    if meta.get("dealScore", "").lstrip("-").isdigit():
        offer.votes = int(meta["dealScore"])
    offer.brand = offer.brand or meta.get("brand", "")
    offer.category = offer.category or meta.get("primaryCategory", "")
    if meta.get("published_at"):
        try:
            offer.posted_at = datetime.fromisoformat(meta["published_at"])
        except ValueError:
            pass
    return offer


class SlickdealsConnector(RetailerConnector):
    id = "slickdeals"
    name = "Slickdeals"
    website = "https://slickdeals.net"
    status = STATUS_TESTED          # checked against the real feed on 2026-12-24
    access_method = "Public deal search feed (RSS). Prices as posted by shoppers."
    source_label = "Posted on Slickdeals"
    min_seconds_between_requests = 3.0
    has_details = True
    seconds_between_detail_pages = 1.0      # deal pages are allowed by Slickdeals' robots.txt

    def search(self, query: str, max_results: int = 25) -> list[RetailerOffer]:
        self.wait_for_rate_limit()
        url = FEED.format(q=urllib.parse.quote_plus(query))
        return parse_feed(http.get(url, check_robots=False), max_results)


    def details(self, offer: RetailerOffer) -> RetailerOffer:
        wait = self.seconds_between_detail_pages - (time.monotonic() - self._last_request)
        if wait > 0:
            time.sleep(wait)
        self._last_request = time.monotonic()
        page = http.get(offer.url).decode("utf-8", "replace")
        return apply_deal_page(offer, page)


CONNECTOR = SlickdealsConnector
