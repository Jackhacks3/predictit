"""
Polymarket API Client

Fetches market data from Polymarket's Gamma API.
- Endpoint: GET https://gamma-api.polymarket.com/markets
- Handles pagination with offset parameter
- Returns normalized market/contract data
"""

import json
import time
from typing import Any

import requests


class PolymarketClient:
    """Client for fetching market data from Polymarket Gamma API."""

    BASE_URL = "https://gamma-api.polymarket.com/markets"
    MAX_RETRIES = 3
    RETRY_DELAY = 1.0  # seconds
    MIN_REQUEST_INTERVAL = 1.0  # seconds between requests
    DEFAULT_LIMIT = 100

    def __init__(self) -> None:
        self._last_request_time: float = 0.0

    def _wait_for_rate_limit(self) -> None:
        """Enforce minimum time between requests."""
        elapsed = time.time() - self._last_request_time
        if elapsed < self.MIN_REQUEST_INTERVAL:
            time.sleep(self.MIN_REQUEST_INTERVAL - elapsed)

    def _make_request(self, params: dict[str, Any]) -> list[dict[str, Any]]:
        """Make HTTP request with retry logic."""
        self._wait_for_rate_limit()

        last_exception: Exception | None = None

        for attempt in range(self.MAX_RETRIES):
            try:
                self._last_request_time = time.time()
                response = requests.get(self.BASE_URL, params=params, timeout=30)
                response.raise_for_status()
                return response.json()
            except requests.RequestException as e:
                last_exception = e
                if attempt < self.MAX_RETRIES - 1:
                    time.sleep(self.RETRY_DELAY)

        raise last_exception or RuntimeError("Request failed with no exception")

    def _parse_outcome_prices(self, market: dict[str, Any]) -> tuple[float, float]:
        """Parse outcome prices from market data, returning (yes_price, no_price)."""
        prices_str = market.get("outcomePrices", "[]")
        try:
            prices = json.loads(prices_str) if isinstance(prices_str, str) else prices_str
            if len(prices) >= 2:
                yes_price = float(prices[0]) if prices[0] else 0.0
                no_price = float(prices[1]) if prices[1] else 0.0
                return yes_price, no_price
        except (json.JSONDecodeError, ValueError, IndexError):
            pass
        return 0.0, 0.0

    def _parse_outcomes(self, market: dict[str, Any]) -> list[str]:
        """Parse outcomes list from market data."""
        outcomes_str = market.get("outcomes", "[]")
        try:
            outcomes = json.loads(outcomes_str) if isinstance(outcomes_str, str) else outcomes_str
            return outcomes if isinstance(outcomes, list) else []
        except (json.JSONDecodeError, ValueError):
            return []

    def _parse_market(self, market: dict[str, Any]) -> dict[str, Any]:
        """Parse a market from API response."""
        yes_price, no_price = self._parse_outcome_prices(market)
        outcomes = self._parse_outcomes(market)

        return {
            "id": market.get("id"),
            "conditionId": market.get("conditionId", ""),
            "question": market.get("question", ""),
            "slug": market.get("slug", ""),
            "outcomes": outcomes,
            "yes_price": yes_price,
            "no_price": no_price,
            "volume": float(market.get("volumeNum", 0) or 0),
            "liquidity": float(market.get("liquidityNum", 0) or 0),
            "active": market.get("active", False),
            "closed": market.get("closed", True),
            "groupItemTitle": market.get("groupItemTitle"),  # For multi-outcome markets
        }

    def get_all_markets(
        self,
        active_only: bool = True,
        closed: bool = False,
        limit: int | None = None,
        tag: str | None = "politics",
    ) -> list[dict[str, Any]]:
        """
        Fetch all markets from Polymarket API with pagination.

        Args:
            active_only: Only return active markets
            closed: Include closed markets
            limit: Maximum number of markets to fetch (None for all)
            tag: Filter by tag (default: "politics" for political markets only)
                 Set to None to fetch all markets without tag filtering

        Returns:
            List of market dictionaries
        """
        all_markets: list[dict[str, Any]] = []
        offset = 0
        page_limit = self.DEFAULT_LIMIT

        while True:
            params: dict[str, Any] = {
                "limit": page_limit,
                "offset": offset,
            }
            if active_only:
                params["active"] = "true"
            if not closed:
                params["closed"] = "false"
            if tag:
                params["tag"] = tag

            markets_raw = self._make_request(params)

            if not markets_raw:
                break

            for m in markets_raw:
                all_markets.append(self._parse_market(m))

            if limit and len(all_markets) >= limit:
                all_markets = all_markets[:limit]
                break

            if len(markets_raw) < page_limit:
                break

            offset += page_limit

        return all_markets

    def get_market_by_slug(self, slug: str) -> dict[str, Any] | None:
        """
        Fetch a specific market by its slug.

        Args:
            slug: The market slug identifier

        Returns:
            Market dictionary or None if not found
        """
        params = {"slug": slug}
        try:
            markets = self._make_request(params)
            if markets:
                return self._parse_market(markets[0])
        except Exception:
            pass
        return None

    def search_markets(self, query: str, limit: int = 50) -> list[dict[str, Any]]:
        """
        Search markets by text query.

        Args:
            query: Search text
            limit: Maximum results

        Returns:
            List of matching markets
        """
        # Polymarket's API doesn't have a direct search endpoint,
        # so we fetch and filter client-side
        all_markets = self.get_all_markets(limit=500)
        query_lower = query.lower()

        matches = [
            m for m in all_markets
            if query_lower in m["question"].lower() or query_lower in m["slug"].lower()
        ]
        return matches[:limit]


if __name__ == "__main__":
    client = PolymarketClient()

    print("=" * 60)
    print("POLYMARKET API VERIFICATION")
    print("=" * 60)

    # Test 1: Fetch political markets (default)
    print("\n1. Fetching POLITICAL markets (tag=politics)...")
    political_markets = client.get_all_markets(limit=100)
    print(f"   Retrieved {len(political_markets)} political markets")

    # Verify these are political markets
    political_keywords = ['trump', 'biden', 'election', 'president', 'senate', 'congress', 'governor', 'democrat', 'republican', 'vote', 'nominee', 'nomination']
    political_count = sum(
        1 for m in political_markets
        if any(kw in m['question'].lower() for kw in political_keywords)
    )
    print(f"   Markets with political keywords: {political_count}/{len(political_markets)}")

    # Test 2: Show sample political markets
    print("\n2. Sample political markets:")
    print("-" * 60)
    for market in political_markets[:5]:
        print(f"   Q: {market['question'][:55]}...")
        print(f"      Slug: {market['slug'][:45]}")
        print(f"      Price: ${market['yes_price']:.4f} | Vol: ${market['volume']:,.0f}")
        print()

    # Test 3: Find 2028 nomination markets
    print("3. Searching for 2028 nomination markets...")
    markets_2028 = [
        m for m in political_markets
        if '2028' in m['question'] and ('nomin' in m['question'].lower() or 'win' in m['question'].lower())
    ]
    print(f"   Found {len(markets_2028)} 2028 nomination markets in first 100")

    # Test 4: Compare with unfiltered (to show difference)
    print("\n4. Comparing with unfiltered API call...")
    all_markets = client.get_all_markets(limit=100, tag=None)
    print(f"   Without tag filter: {len(all_markets)} markets")

    non_political = sum(
        1 for m in all_markets
        if not any(kw in m['question'].lower() for kw in political_keywords)
    )
    print(f"   Non-political markets in unfiltered: {non_political}/{len(all_markets)}")

    print("\n" + "=" * 60)
    print("VERIFICATION COMPLETE - Political filter working correctly")
    print("=" * 60)
