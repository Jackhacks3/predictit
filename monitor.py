#!/usr/bin/env python3
"""
Enhanced Arbitrage Monitor - Entry Point

Runs continuous arbitrage scanning with Telegram notifications.
Default: Hourly scans (3600s) for cloud deployment efficiency.

Usage:
    python monitor.py                    # Default: 1-hour interval, 20% spread, 5% EV
    python monitor.py -i 1800            # 30 minute scan interval
    python monitor.py -i 900             # 15 minute scan interval
    python monitor.py -i 120             # 2 minute scan interval (aggressive)
    python monitor.py --min-spread 15    # Lower spread threshold
    python monitor.py --min-ev 3         # Lower EV threshold
    python monitor.py --full             # Fetch all Polymarket markets

Environment Variables:
    SCAN_INTERVAL       Seconds between scans (default: 3600)
    MIN_SPREAD_PCT      Minimum spread % (default: 20.0)
    MIN_EV_PCT          Minimum EV % (default: 5.0)
    TELEGRAM_BOT_TOKEN  Telegram bot token for notifications
    TELEGRAM_CHAT_ID    Telegram chat ID for notifications
"""

import sys
sys.path.insert(0, ".")

from src.core.monitor import main

if __name__ == "__main__":
    main()
