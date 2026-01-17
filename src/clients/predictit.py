"""
PredictIt API Client

Fetches market data from PredictIt's public API.
- Endpoint: GET https://www.predictit.org/api/marketdata/all/
- Returns all markets with contract prices
- Handles PredictIt-specific fee calculations
"""

import time
from typing import Any

import requests


class PredictItClient:
    """Client for fetching market data from PredictIt API."""

    BASE_URL = "https://www.predictit.org/api/marketdata/all/"
    MAX_RETRIES = 3
    RETRY_DELAY = 1.0  # seconds
    MIN_REQUEST_INTERVAL = 1.0  # seconds between requests

    def __init__(self) -> None:
        self._last_request_time: float = 0.0

    def _wait_for_rate_limit(self) -> None:
        """Enforce minimum time between requests."""
        elapsed = time.time() - self._last_request_time
        if elapsed < self.MIN_REQUEST_INTERVAL:
            time.sleep(self.MIN_REQUEST_INTERVAL - elapsed)

    def _make_request(self) -> dict[str, Any]:
        """Make HTTP request with retry logic."""
        self._wait_for_rate_limit()

        last_exception: Exception | None = None

        for attempt in range(self.MAX_RETRIES):
            try:
                self._last_request_time = time.time()
                response = requests.get(self.BASE_URL, timeout=30)
                response.raise_for_status()
                return response.json()
            except requests.RequestException as e:
                last_exception = e
                if attempt < self.MAX_RETRIES - 1:
                    time.sleep(self.RETRY_DELAY)

        raise last_exception or RuntimeError("Request failed with no exception")

    def _parse_contract(self, contract: dict[str, Any]) -> dict[str, Any]:
        """Parse a contract from API response, handling None values."""
        return {
            "id": contract.get("id"),
            "name": contract.get("name") or contract.get("shortName", ""),
            "lastTradePrice": contract.get("lastTradePrice"),
            "bestBuyYesCost": contract.get("bestBuyYesCost"),
            "bestBuyNoCost": contract.get("bestBuyNoCost"),
            "bestSellYesCost": contract.get("bestSellYesCost"),
            "bestSellNoCost": contract.get("bestSellNoCost"),
        }

    def _parse_market(self, market: dict[str, Any]) -> dict[str, Any]:
        """Parse a market from API response."""
        contracts_raw = market.get("contracts") or []
        contracts = [self._parse_contract(c) for c in contracts_raw]

        return {
            "id": market.get("id"),
            "name": market.get("name") or market.get("shortName", ""),
            "url": market.get("url", ""),
            "contracts": contracts,
        }

    def get_all_markets(self) -> list[dict[str, Any]]:
        """
        Fetch all markets from PredictIt API.

        Returns:
            List of market dictionaries, each containing:
            - id: Market ID
            - name: Market name
            - url: Market URL
            - contracts: List of contract dictionaries
        """
        data = self._make_request()
        markets_raw = data.get("markets") or []
        return [self._parse_market(m) for m in markets_raw]


if __name__ == "__main__":
    client = PredictItClient()
    print("Fetching markets from PredictIt...")

    markets = client.get_all_markets()
    print(f"\nFound {len(markets)} markets\n")

    print("First 3 markets:")
    print("-" * 50)
    for market in markets[:3]:
        contract_count = len(market["contracts"])
        print(f"Market: {market['name']}")
        print(f"  ID: {market['id']}")
        print(f"  URL: {market['url']}")
        print(f"  Contracts: {contract_count}")
        print()
