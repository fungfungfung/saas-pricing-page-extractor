"""Pure-stdlib SaaS /pricing page extractor & deterministic change-detection hasher."""
from __future__ import annotations

import hashlib
import ipaddress
import json
import re
import socket
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from typing import Any, Callable, Dict, List, Optional, Tuple

USER_AGENT = "FLabs-Pricing-Extractor/1.0 (+https://apify.com/deft_pumice)"
CURR_MAP = {"$": "USD", "€": "EUR", "£": "GBP", "¥": "JPY"}
PLAN_WORDS = re.compile(
    r"^(free|hobby|starter|basic|personal|lite|plus|pro|professional|standard|growth|team|teams|business|scale|premium|enterprise|custom|agency|ultimate)$",
    re.I,
)
PRICE_RE = re.compile(
    r"(?P<sym>[$€£¥])\s?(?P<amt>\d{1,5}(?:,\d{3})*(?:\.\d{1,2})?)\s*(?P<intv>(?:/|per\s+)?(?:mo(?:nth)?|yr|year|seat|user|agent|one[- ]?time))?",
    re.I,
)


def normalize_url(raw: str) -> str:
    s = (raw or "").strip()
    if s and not re.match(r"^https?://", s, re.I):
        s = "https://" + s
    return s


def validate_public_url(url: str, resolve_dns: bool = True) -> Tuple[bool, str]:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https"):
        return False, "Only http/https allowed."
    host = (parsed.hostname or "").strip().lower()
    if not host or host in ("localhost", "localhost.localdomain") or host.endswith(".local"):
        return False, "Localhost/local host blocked."
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            return False, "Private/loopback IP blocked."
        return True, "ok"
    except ValueError:
        pass
    if resolve_dns:
        try:
            for info in socket.getaddrinfo(host, None):
                ip = ipaddress.ip_address(info[4][0])
                if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
                    return False, f"Resolves to blocked IP {info[4][0]}"
        except socket.gaierror:
            return False, "DNS resolution failed."
    return True, "ok"


class _PricingParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._skip = 0
        self._in_heading = False
        self._h_buf: List[str] = []
        self.headings: List[str] = []
        self.chunks: List[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        t = tag.lower()
        if t in ("script", "style", "noscript", "svg"):
            self._skip += 1
        elif t in ("h1", "h2", "h3", "h4"):
            self._in_heading = True
            self._h_buf = []

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in ("script", "style", "noscript", "svg"):
            self._skip = max(0, self._skip - 1)
        elif t in ("h1", "h2", "h3", "h4") and self._in_heading:
            self._in_heading = False
            txt = " ".join("".join(self._h_buf).split())
            if txt:
                self.headings.append(txt)

    def handle_data(self, data: str) -> None:
        if self._skip > 0:
            return
        if self._in_heading:
            self._h_buf.append(data)
        s = data.strip()
        if s:
            self.chunks.append(s)


def _fetch_html(url: str, timeout: int = 10) -> Tuple[int, str]:
    ok, reason = validate_public_url(url, resolve_dns=True)
    if not ok:
        raise ValueError(reason)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html,*/*;q=0.8"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read(350_000).decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        return exc.code, ""
    except Exception:
        return 0, ""


def extract_pricing(
    raw_url: str,
    *,
    timeout: int = 10,
    fetch_fn: Optional[Callable[[str, int], Tuple[int, str]]] = None,
) -> Dict[str, Any]:
    url = normalize_url(raw_url)
    ok, reason = validate_public_url(url, resolve_dns=(fetch_fn is None))
    if not ok:
        return {"url": url, "error": f"Blocked: {reason}", "pricesFound": [], "planCount": 0, "pricingHash": ""}

    fetcher = fetch_fn or _fetch_html
    status, html = fetcher(url, timeout)
    if not html or status < 200 or status >= 400:
        return {"url": url, "httpStatus": status, "error": f"HTTP {status}", "pricesFound": [], "planCount": 0, "pricingHash": ""}

    p = _PricingParser()
    try:
        p.feed(html)
    except Exception:
        pass
    text = " ".join(p.chunks)

    seen_keys = set()
    prices: List[Dict[str, Any]] = []
    curr_counts: Dict[str, int] = {}
    for m in PRICE_RE.finditer(text):
        sym = m.group("sym")
        curr = CURR_MAP.get(sym, "USD")
        amt = float(m.group("amt").replace(",", ""))
        if amt > 50000:
            continue
        raw_i = (m.group("intv") or "").lower()
        if "year" in raw_i or "yr" in raw_i:
            intv = "year"
        elif "seat" in raw_i or "user" in raw_i or "agent" in raw_i:
            intv = "seat"
        elif "mo" in raw_i:
            intv = "month"
        elif "one" in raw_i:
            intv = "one-time"
        else:
            intv = "unspecified"
        key = (curr, amt, intv)
        if key in seen_keys:
            continue
        seen_keys.add(key)
        curr_counts[curr] = curr_counts.get(curr, 0) + 1
        prices.append({"raw": m.group(0).strip(), "amount": amt, "currency": curr, "interval": intv})

    prices.sort(key=lambda x: (x["amount"], x["interval"]))
    paid = [x["amount"] for x in prices if x["amount"] > 0]
    curr_det = max(curr_counts.items(), key=lambda kv: kv[1])[0] if curr_counts else "USD"

    plans = []
    for h in p.headings:
        w = h.strip().split()
        if 1 <= len(w) <= 2 and PLAN_WORDS.match(w[0]):
            tname = w[0].title()
            if tname not in plans:
                plans.append(tname)

    has_free = bool(re.search(r"\b(free\s+(tier|plan|forever|trial)|\$0(?:\.00)?)\b", text, re.I)) or any(x["amount"] == 0 for x in prices)
    has_ent = bool(re.search(r"\b(contact\s+sales|custom\s+pricing|talk\s+to\s+sales|enterprise)\b", text, re.I))
    has_annual = bool(re.search(r"\b(billed\s+annually|pay\s+yearly|annual\s+billing|save\s+\d{1,2}%)\b", text, re.I))
    pcts = [int(x) for x in re.findall(r"save\s+(?:up\s+to\s+)?(\d{1,2})\s*%", text, re.I)]
    ann_pct = max(pcts) if pcts else 0

    sig_payload = json.dumps({
        "prices": [(x["currency"], x["amount"], x["interval"]) for x in prices],
        "plans": sorted(plans),
        "free": has_free,
        "ent": has_ent,
        "ann_pct": ann_pct,
    }, sort_keys=True)
    phash = hashlib.sha256(sig_payload.encode("utf-8")).hexdigest()[:16]

    return {
        "url": url,
        "httpStatus": status,
        "currencyDetected": curr_det,
        "pricesFound": prices[:25],
        "minPrice": min(paid) if paid else 0.0,
        "maxPrice": max(paid) if paid else 0.0,
        "hasFreeTier": has_free,
        "hasEnterpriseCustom": has_ent,
        "hasAnnualToggle": has_annual,
        "annualDiscountPct": ann_pct,
        "planHeadings": plans,
        "planCount": len(plans),
        "pricingHash": phash,
    }
