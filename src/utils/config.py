"""
Configuration Module

Loads settings from environment variables and mapping files.
- API endpoints
- Fee percentages
- Threshold values for signals
- Contract mappings between platforms
"""

import json
from pathlib import Path
from typing import Any


# API Endpoints
PREDICTIT_API_URL = "https://www.predictit.org/api/marketdata/all/"
POLYMARKET_API_URL = "https://gamma-api.polymarket.com/markets"

# PredictIt Fees
PREDICTIT_PROFIT_FEE = 0.10  # 10% on profits
PREDICTIT_WITHDRAWAL_FEE = 0.05  # 5% on withdrawal
PREDICTIT_POSITION_LIMIT = 850  # $850 max per contract

# Signal Thresholds
MIN_SPREAD_PCT = 5.0  # Minimum spread to flag
MIN_NET_EV_PCT = 3.0  # Minimum net EV to flag
MIN_VOLUME_HIGH_CONFIDENCE = 100_000  # Polymarket volume for HIGH confidence
MIN_VOLUME_MEDIUM_CONFIDENCE = 10_000  # Polymarket volume for MEDIUM confidence

# File Paths
PROJECT_ROOT = Path(__file__).parent.parent.parent
DATA_DIR = PROJECT_ROOT / "data"
OUTPUT_DIR = PROJECT_ROOT / "output"
MAPPINGS_FILE = DATA_DIR / "contract_mappings.json"


def load_mappings() -> dict[str, Any]:
    """
    Load contract mappings from JSON file.

    Returns:
        Dictionary containing:
        - mappings: List of market mappings between PredictIt and Polymarket
        - nickname_mappings: Dictionary of politician nickname normalizations

    Raises:
        FileNotFoundError: If mappings file doesn't exist
        json.JSONDecodeError: If mappings file is invalid JSON
    """
    if not MAPPINGS_FILE.exists():
        raise FileNotFoundError(f"Mappings file not found: {MAPPINGS_FILE}")

    with open(MAPPINGS_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def get_predictit_market_ids() -> list[int]:
    """Get list of all mapped PredictIt market IDs."""
    mappings = load_mappings()
    return [m["predictit_market_id"] for m in mappings.get("mappings", [])]


def get_polymarket_slugs() -> list[str]:
    """Get list of all mapped Polymarket slugs."""
    mappings = load_mappings()
    return [m["polymarket_slug"] for m in mappings.get("mappings", [])]


def normalize_name(name: str) -> str:
    """
    Normalize a politician name using nickname mappings.

    Args:
        name: Raw name from API

    Returns:
        Normalized name, or original if no mapping exists
    """
    mappings = load_mappings()
    nickname_map = mappings.get("nickname_mappings", {})
    return nickname_map.get(name, name)


if __name__ == "__main__":
    print("Configuration Settings")
    print("=" * 50)
    print(f"PredictIt API: {PREDICTIT_API_URL}")
    print(f"Polymarket API: {POLYMARKET_API_URL}")
    print(f"Profit Fee: {PREDICTIT_PROFIT_FEE:.0%}")
    print(f"Withdrawal Fee: {PREDICTIT_WITHDRAWAL_FEE:.0%}")
    print(f"Min Spread: {MIN_SPREAD_PCT}%")
    print(f"Min Net EV: {MIN_NET_EV_PCT}%")
    print()

    print("Loading mappings...")
    mappings = load_mappings()
    print(f"Found {len(mappings['mappings'])} market mappings:")
    for m in mappings["mappings"]:
        print(f"  - {m['name']}")
        print(f"    PredictIt ID: {m['predictit_market_id']}")
        print(f"    Polymarket: {m['polymarket_slug']}")
        print(f"    Contracts: {len(m['contracts'])}")
    print()

    print("Nickname mappings:")
    for nick, full in mappings.get("nickname_mappings", {}).items():
        print(f"  {nick} -> {full}")
