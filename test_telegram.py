#!/usr/bin/env python3
"""
Test Telegram notifications.

Usage:
    python test_telegram.py

Requires .env file with:
    TELEGRAM_BOT_TOKEN=your_bot_token
    TELEGRAM_CHAT_ID=your_chat_id
"""

import os
import sys

# Load .env
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    print("Note: python-dotenv not installed, using environment variables directly")

# Check credentials
token = os.environ.get("TELEGRAM_BOT_TOKEN")
chat_id = os.environ.get("TELEGRAM_CHAT_ID")

if not token or not chat_id:
    print("ERROR: Missing Telegram credentials!")
    print()
    print("Please create a .env file with:")
    print("  TELEGRAM_BOT_TOKEN=your_bot_token")
    print("  TELEGRAM_CHAT_ID=your_chat_id")
    print()
    print("To get these:")
    print("1. Message @BotFather on Telegram and send /newbot")
    print("2. Copy the bot token")
    print("3. Message @userinfobot to get your chat ID")
    sys.exit(1)

print(f"Telegram Bot Token: {token[:10]}...{token[-5:]}")
print(f"Telegram Chat ID: {chat_id}")
print()

# Import and test
sys.path.insert(0, ".")
from src.utils.notifications import get_notification_manager

print("Sending test notifications to Telegram...")
print()

manager = get_notification_manager()

# Test 1: Entry signal
print("1. Sending ENTRY signal...")
manager.send_entry_signal(
    contract_name="Test Candidate",
    action="BUY_YES",
    predictit_price=0.35,
    polymarket_price=0.45,
    spread_pct=28.6,
    ev_pct=12.5,
    confidence="HIGH",
    url="https://www.predictit.org/markets/detail/8152",
)

import time
time.sleep(2)

# Test 2: Exit signal
print("2. Sending EXIT signal...")
manager.send_exit_signal(
    contract_name="Test Candidate",
    reason="Take profit target reached",
    entry_price=0.35,
    current_price=0.50,
    pnl_pct=42.9,
)

time.sleep(2)

# Test 3: Error
print("3. Sending ERROR signal...")
manager.send_error("This is a test error message")

print()
print("✓ Test complete! Check your Telegram for 3 messages.")
