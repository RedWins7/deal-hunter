"""
One polite way for every store connection to fetch data from the internet.

- Identifies itself honestly as Deal Hunter (no pretending to be a browser).
- Reads the site's robots.txt first and refuses pages the site doesn't allow
  (unless a connector notes that the owner decided otherwise for that site).
- Never retries around a block: a 403/429 answer is reported, not worked around.
"""

from __future__ import annotations

import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser

from .. import APP_VERSION, UPDATE_REPO
from .base import RetailerError

USER_AGENT = f"DealHunter/{APP_VERSION} (personal deal finder; https://github.com/{UPDATE_REPO})"
_ROBOTS: dict[str, urllib.robotparser.RobotFileParser] = {}


def allowed_by_robots(url: str, timeout: float = 15.0) -> bool:
    """Does the site's robots.txt allow Deal Hunter to fetch this URL?"""
    parts = urllib.parse.urlsplit(url)
    root = f"{parts.scheme}://{parts.netloc}"
    parser = _ROBOTS.get(root)
    if parser is None:
        parser = urllib.robotparser.RobotFileParser()
        try:
            text = _fetch(f"{root}/robots.txt", timeout).decode("utf-8", "replace")
            parser.parse(text.splitlines())
        except RetailerError as exc:
            if "404" in str(exc):             # no robots.txt: the site sets no rules
                parser.parse([])
            else:
                raise
        _ROBOTS[root] = parser
    return parser.can_fetch(USER_AGENT, url)


def get(url: str, timeout: float = 20.0, check_robots: bool = True) -> bytes:
    """
    Fetch a URL if the site's rules allow it. check_robots=False only where the
    app's owner decided otherwise for that site (see the connector's notes).
    """
    if check_robots and not allowed_by_robots(url, timeout):
        raise RetailerError("this site doesn't allow automatic searches")
    return _fetch(url, timeout)


def _fetch(url: str, timeout: float) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read(5_000_000)
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403, 429):
            raise RetailerError(f"the site refused the request ({exc.code})") from exc
        raise RetailerError(f"the site answered with an error ({exc.code})") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise RetailerError("couldn't connect. Check your internet connection") from exc
