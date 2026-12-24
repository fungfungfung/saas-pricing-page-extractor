"""Apify Actor entrypoint for SaaS Pricing-Page & Competitor Offer Extractor."""
from __future__ import annotations

import asyncio
from typing import Any, Dict, List

from src.extractor import extract_pricing

try:
    from apify import Actor
except ImportError:  # pragma: no cover
    Actor = None  # type: ignore


async def main() -> None:
    if Actor is None:
        raise RuntimeError("apify SDK not installed.")
    async with Actor:
        inp: Dict[str, Any] = await Actor.get_input() or {}
        urls: List[str] = inp.get("urls") or ["https://linear.app/pricing", "https://vercel.com/pricing"]
        timeout_s = max(3, min(25, int(inp.get("timeoutSeconds", 10))))
        for u in urls:
            res = extract_pricing(str(u), timeout=timeout_s)
            await Actor.push_data(res)
            try:
                await Actor.charge(event_name="page-extracted", count=1)
            except Exception as exc:
                Actor.log.warning(f"Charge skipped: {exc}")
            Actor.log.info(f"{u} -> min={res.get('minPrice')} max={res.get('maxPrice')} hash={res.get('pricingHash')}")


if __name__ == "__main__":
    asyncio.run(main())
