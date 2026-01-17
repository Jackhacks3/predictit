"""
Notification System

Sends alerts when arbitrage opportunities are found or positions need attention.
Supports multiple notification methods:
- Console (always on)
- Desktop toast notifications (Windows)
- Sound alerts
- Telegram bot (requires TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID)
- Webhook (Discord/Slack/custom)
"""

import json
import os
import subprocess
import sys
import threading
import urllib.request
import urllib.parse
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Any, Callable

# Load environment variables from .env file
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


class AlertType(Enum):
    """Types of alerts."""
    ENTRY_SIGNAL = "entry"      # New profitable position found
    EXIT_SIGNAL = "exit"        # Time to close position
    PRICE_ALERT = "price"       # Significant price movement
    ERROR = "error"             # System error


@dataclass
class Alert:
    """Represents an alert to be sent."""
    alert_type: AlertType
    title: str
    message: str
    data: dict[str, Any] | None = None
    priority: int = 1  # 1=normal, 2=high, 3=urgent
    timestamp: datetime | None = None

    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.now()


class NotificationManager:
    """Manages sending notifications through multiple channels."""

    def __init__(self):
        self._handlers: list[Callable[[Alert], None]] = []
        self._enabled = True

        # Always add console handler
        self.add_handler(self._console_handler)

        # Add Windows toast if available
        if sys.platform == "win32":
            self.add_handler(self._windows_toast_handler)

        # Add sound handler
        self.add_handler(self._sound_handler)

        # Add Telegram if configured
        telegram_token = os.environ.get("TELEGRAM_BOT_TOKEN")
        telegram_chat_id = os.environ.get("TELEGRAM_CHAT_ID")
        if telegram_token and telegram_chat_id:
            self.add_handler(lambda alert: self._telegram_handler(alert, telegram_token, telegram_chat_id))
            print(f"[OK] Telegram notifications enabled (chat: {telegram_chat_id[:6]}...)")

        # Add webhook if configured
        webhook_url = os.environ.get("ALERT_WEBHOOK_URL")
        if webhook_url:
            self.add_handler(lambda alert: self._webhook_handler(alert, webhook_url))

    def add_handler(self, handler: Callable[[Alert], None]) -> None:
        """Add a notification handler."""
        self._handlers.append(handler)

    def send(self, alert: Alert) -> None:
        """Send alert through all handlers."""
        if not self._enabled:
            return

        for handler in self._handlers:
            try:
                # Run handlers in separate threads to avoid blocking
                thread = threading.Thread(target=handler, args=(alert,), daemon=True)
                thread.start()
            except Exception as e:
                print(f"Notification handler error: {e}", file=sys.stderr)

    def send_entry_signal(
        self,
        contract_name: str,
        action: str,
        predictit_price: float,
        polymarket_price: float,
        spread_pct: float,
        ev_pct: float,
        confidence: str,
        url: str,
    ) -> None:
        """Send alert for new entry opportunity."""
        alert = Alert(
            alert_type=AlertType.ENTRY_SIGNAL,
            title=f"🎯 ENTRY: {action} {contract_name}",
            message=(
                f"Spread: {spread_pct:+.1f}% | EV: {ev_pct:+.1f}%\n"
                f"PredictIt: ${predictit_price:.2f} | Polymarket: ${polymarket_price:.2f}\n"
                f"Confidence: {confidence}"
            ),
            data={
                "contract": contract_name,
                "action": action,
                "predictit_price": predictit_price,
                "polymarket_price": polymarket_price,
                "spread_pct": spread_pct,
                "ev_pct": ev_pct,
                "confidence": confidence,
                "url": url,
            },
            priority=3 if confidence == "HIGH" else 2,
        )
        self.send(alert)

    def send_exit_signal(
        self,
        contract_name: str,
        reason: str,
        entry_price: float,
        current_price: float,
        pnl_pct: float,
    ) -> None:
        """Send alert to exit a position."""
        alert = Alert(
            alert_type=AlertType.EXIT_SIGNAL,
            title=f"🚪 EXIT: {contract_name}",
            message=(
                f"Reason: {reason}\n"
                f"Entry: ${entry_price:.2f} | Current: ${current_price:.2f}\n"
                f"P&L: {pnl_pct:+.1f}%"
            ),
            data={
                "contract": contract_name,
                "reason": reason,
                "entry_price": entry_price,
                "current_price": current_price,
                "pnl_pct": pnl_pct,
            },
            priority=3,
        )
        self.send(alert)

    def send_error(self, error_message: str) -> None:
        """Send error alert."""
        alert = Alert(
            alert_type=AlertType.ERROR,
            title="⚠️ Scanner Error",
            message=error_message,
            priority=2,
        )
        self.send(alert)

    def _console_handler(self, alert: Alert) -> None:
        """Print alert to console with formatting."""
        timestamp = alert.timestamp.strftime("%H:%M:%S") if alert.timestamp else ""

        # Color codes for terminal
        colors = {
            AlertType.ENTRY_SIGNAL: "\033[92m",  # Green
            AlertType.EXIT_SIGNAL: "\033[93m",   # Yellow
            AlertType.PRICE_ALERT: "\033[94m",   # Blue
            AlertType.ERROR: "\033[91m",         # Red
        }
        reset = "\033[0m"
        color = colors.get(alert.alert_type, "")

        # Remove emojis for Windows console compatibility
        title = alert.title.encode('ascii', 'ignore').decode('ascii')
        message = alert.message.encode('ascii', 'ignore').decode('ascii')

        try:
            print()
            print(f"{color}{'=' * 60}{reset}")
            print(f"{color}[{timestamp}] {title}{reset}")
            print(f"{color}{'-' * 60}{reset}")
            print(message)
            if alert.data and alert.data.get("url"):
                print(f"\nLink: {alert.data['url']}")
            print(f"{color}{'=' * 60}{reset}")
            print()
        except UnicodeEncodeError:
            # Fallback for encoding issues
            print(f"\n{'=' * 60}")
            print(f"[{timestamp}] ALERT: {alert.alert_type.value}")
            print(f"{'=' * 60}\n")

    def _windows_toast_handler(self, alert: Alert) -> None:
        """Send Windows toast notification."""
        try:
            # Use PowerShell to send toast notification
            script = f'''
            [Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
            [Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null

            $template = @"
            <toast>
                <visual>
                    <binding template="ToastText02">
                        <text id="1">{alert.title}</text>
                        <text id="2">{alert.message.replace(chr(10), ' ')[:200]}</text>
                    </binding>
                </visual>
                <audio src="ms-winsoundevent:Notification.Default"/>
            </toast>
"@

            $xml = New-Object Windows.Data.Xml.Dom.XmlDocument
            $xml.LoadXml($template)
            $toast = [Windows.UI.Notifications.ToastNotification]::new($xml)
            [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier("PredictIt Scanner").Show($toast)
            '''

            subprocess.run(
                ["powershell", "-Command", script],
                capture_output=True,
                timeout=5,
            )
        except Exception:
            pass  # Silent fail for toast notifications

    def _sound_handler(self, alert: Alert) -> None:
        """Play sound alert."""
        if alert.priority < 2:
            return  # Only play sound for high priority

        try:
            if sys.platform == "win32":
                import winsound
                # Different sounds for different alert types
                if alert.alert_type == AlertType.ENTRY_SIGNAL:
                    winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
                elif alert.alert_type == AlertType.EXIT_SIGNAL:
                    winsound.MessageBeep(winsound.MB_ICONHAND)
                else:
                    winsound.MessageBeep()
            else:
                # Unix: use bell character
                print("\a", end="", flush=True)
        except Exception:
            pass

    def _webhook_handler(self, alert: Alert, webhook_url: str) -> None:
        """Send alert to webhook (Discord/Slack compatible)."""
        try:
            # Format for Discord/Slack
            color = {
                AlertType.ENTRY_SIGNAL: 0x00FF00,  # Green
                AlertType.EXIT_SIGNAL: 0xFFFF00,   # Yellow
                AlertType.ERROR: 0xFF0000,         # Red
            }.get(alert.alert_type, 0x808080)

            payload = {
                "embeds": [{
                    "title": alert.title,
                    "description": alert.message,
                    "color": color,
                    "timestamp": alert.timestamp.isoformat() if alert.timestamp else None,
                    "fields": [],
                }]
            }

            # Add data fields if present
            if alert.data:
                for key, value in alert.data.items():
                    if key != "url" and value is not None:
                        payload["embeds"][0]["fields"].append({
                            "name": key.replace("_", " ").title(),
                            "value": str(value),
                            "inline": True,
                        })

            data = json.dumps(payload).encode("utf-8")
            req = urllib.request.Request(
                webhook_url,
                data=data,
                headers={"Content-Type": "application/json"},
            )
            urllib.request.urlopen(req, timeout=10)
        except Exception as e:
            print(f"Webhook error: {e}", file=sys.stderr)

    def _telegram_handler(self, alert: Alert, bot_token: str, chat_id: str) -> None:
        """Send alert via Telegram bot."""
        try:
            # Format message with emoji based on alert type
            emoji = {
                AlertType.ENTRY_SIGNAL: "🎯",
                AlertType.EXIT_SIGNAL: "🚪",
                AlertType.PRICE_ALERT: "📊",
                AlertType.ERROR: "⚠️",
            }.get(alert.alert_type, "📢")

            # Build formatted message
            lines = [
                f"{emoji} *{self._escape_markdown(alert.title)}*",
                "",
                self._escape_markdown(alert.message),
            ]

            # Add data fields for entry signals
            if alert.data:
                if alert.data.get("url"):
                    lines.append("")
                    lines.append(f"🔗 [Open on PredictIt]({alert.data['url']})")

                if alert.alert_type == AlertType.ENTRY_SIGNAL:
                    lines.append("")
                    lines.append("─" * 20)
                    if alert.data.get("spread_pct"):
                        lines.append(f"📈 Spread: `{alert.data['spread_pct']:+.1f}%`")
                    if alert.data.get("ev_pct"):
                        lines.append(f"💰 EV: `{alert.data['ev_pct']:+.1f}%`")
                    if alert.data.get("confidence"):
                        conf = alert.data['confidence']
                        conf_emoji = "🟢" if conf == "HIGH" else "🟡" if conf == "MEDIUM" else "🔴"
                        lines.append(f"{conf_emoji} Confidence: `{conf}`")

            # Add timestamp
            if alert.timestamp:
                lines.append("")
                lines.append(f"🕐 {alert.timestamp.strftime('%Y-%m-%d %H:%M:%S')}")

            message = "\n".join(lines)

            # Send via Telegram API
            url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
            payload = {
                "chat_id": chat_id,
                "text": message,
                "parse_mode": "Markdown",
                "disable_web_page_preview": False,
            }

            data = urllib.parse.urlencode(payload).encode("utf-8")
            req = urllib.request.Request(url, data=data)
            response = urllib.request.urlopen(req, timeout=10)

            # Check response
            result = json.loads(response.read().decode("utf-8"))
            if not result.get("ok"):
                print(f"Telegram API error: {result}", file=sys.stderr)

        except Exception as e:
            print(f"Telegram error: {e}", file=sys.stderr)

    def send_detailed_signal_report(self, signal: Any) -> None:
        """Send a detailed in-depth report for a viable arbitrage position."""
        # Import here to avoid circular imports
        from src.core.calculator import calculate_net_ev, MAX_POSITION

        # Calculate detailed metrics
        if signal.action == "BUY_YES":
            ev_details = calculate_net_ev(signal.predictit_price, signal.polymarket_price)
            buy_price = signal.predictit_price
        else:  # BUY_NO
            no_price = 1.0 - signal.predictit_price
            no_win_prob = 1.0 - signal.polymarket_price
            ev_details = calculate_net_ev(no_price, no_win_prob)
            buy_price = no_price

        # Calculate position sizing
        num_contracts = int(MAX_POSITION / buy_price) if buy_price > 0 else 0
        total_investment = num_contracts * buy_price
        potential_profit = ev_details["net_profit_if_win"] * num_contracts
        expected_profit = ev_details["expected_value"] * num_contracts

        # Build detailed report
        alert = Alert(
            alert_type=AlertType.ENTRY_SIGNAL,
            title=f"ARBITRAGE: {signal.action} {signal.contract_name}",
            message="",  # We'll build custom message below
            data={
                "signal": signal,
                "ev_details": ev_details,
                "num_contracts": num_contracts,
                "total_investment": total_investment,
                "potential_profit": potential_profit,
                "expected_profit": expected_profit,
            },
            priority=3 if signal.confidence == "HIGH" else 2,
        )

        # Send via Telegram with detailed format
        telegram_token = os.environ.get("TELEGRAM_BOT_TOKEN")
        telegram_chat_id = os.environ.get("TELEGRAM_CHAT_ID")

        if telegram_token and telegram_chat_id:
            self._send_detailed_telegram_report(
                signal, ev_details, num_contracts, total_investment,
                potential_profit, expected_profit, telegram_token, telegram_chat_id
            )

        # Also send to console
        self._console_detailed_report(signal, ev_details, num_contracts,
                                       total_investment, potential_profit, expected_profit)

    def _send_detailed_telegram_report(
        self, signal: Any, ev_details: dict, num_contracts: int,
        total_investment: float, potential_profit: float, expected_profit: float,
        bot_token: str, chat_id: str
    ) -> None:
        """Send detailed Telegram report for arbitrage signal."""
        try:
            conf_emoji = "🟢" if signal.confidence == "HIGH" else "🟡" if signal.confidence == "MEDIUM" else "🔴"
            action_emoji = "📈" if signal.action == "BUY_YES" else "📉"

            # Build detailed message
            lines = [
                "━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
                f"🎯 *ARBITRAGE OPPORTUNITY*",
                "━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
                "",
                f"*{self._escape_markdown(signal.contract_name)}*",
                f"📋 Market: {self._escape_markdown(signal.market_name[:40])}...",
                "",
                "┌─────────────────────────────┐",
                f"│ {action_emoji} Action: *{signal.action}*",
                f"│ {conf_emoji} Confidence: *{signal.confidence}*",
                "└─────────────────────────────┘",
                "",
                "*💵 PRICE COMPARISON*",
                "```",
                f"PredictIt:  ${signal.predictit_price:.4f}",
                f"Polymarket: ${signal.polymarket_price:.4f}",
                f"Spread:     {signal.spread_pct:+.2f}%",
                "```",
                "",
                "*📊 EXPECTED VALUE ANALYSIS*",
                "```",
                f"Gross Profit/Win: ${ev_details['gross_profit_if_win']:.4f}",
                f"Net Profit/Win:   ${ev_details['net_profit_if_win']:.4f}",
                f"Loss if Wrong:    ${ev_details['loss_if_lose']:.4f}",
                f"Expected Value:   ${ev_details['expected_value']:.4f}",
                f"EV Percentage:    {ev_details['ev_percentage']:+.2f}%",
                f"Breakeven Prob:   {ev_details['breakeven_probability']*100:.1f}%",
                "```",
                "",
                "*💰 POSITION SIZING ($850 max)*",
                "```",
                f"Max Contracts:    {num_contracts}",
                f"Total Investment: ${total_investment:.2f}",
                f"Potential Profit: ${potential_profit:.2f}",
                f"Expected Profit:  ${expected_profit:.2f}",
                "```",
                "",
                "*🔗 LINKS*",
                f"• [PredictIt]({signal.predictit_url})",
                f"• [Polymarket](https://polymarket.com/event/{signal.polymarket_slug})",
                "",
                "━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
                f"🕐 {signal.timestamp.strftime('%Y-%m-%d %H:%M:%S')}",
            ]

            message = "\n".join(lines)

            # Send via Telegram API
            url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
            payload = {
                "chat_id": chat_id,
                "text": message,
                "parse_mode": "Markdown",
                "disable_web_page_preview": True,
            }

            data = urllib.parse.urlencode(payload).encode("utf-8")
            req = urllib.request.Request(url, data=data)
            response = urllib.request.urlopen(req, timeout=10)

            result = json.loads(response.read().decode("utf-8"))
            if not result.get("ok"):
                print(f"Telegram API error: {result}", file=sys.stderr)

        except Exception as e:
            print(f"Telegram detailed report error: {e}", file=sys.stderr)

    def _console_detailed_report(
        self, signal: Any, ev_details: dict, num_contracts: int,
        total_investment: float, potential_profit: float, expected_profit: float
    ) -> None:
        """Print detailed report to console."""
        print()
        print("=" * 60)
        print(f"DETAILED SIGNAL REPORT: {signal.action} {signal.contract_name}")
        print("=" * 60)
        print(f"Market: {signal.market_name}")
        print(f"Confidence: {signal.confidence}")
        print()
        print("PRICE COMPARISON:")
        print(f"  PredictIt:  ${signal.predictit_price:.4f}")
        print(f"  Polymarket: ${signal.polymarket_price:.4f}")
        print(f"  Spread:     {signal.spread_pct:+.2f}%")
        print()
        print("EXPECTED VALUE ANALYSIS:")
        print(f"  Gross Profit if Win: ${ev_details['gross_profit_if_win']:.4f}")
        print(f"  Net Profit if Win:   ${ev_details['net_profit_if_win']:.4f}")
        print(f"  Loss if Wrong:       ${ev_details['loss_if_lose']:.4f}")
        print(f"  Expected Value:      ${ev_details['expected_value']:.4f}")
        print(f"  EV Percentage:       {ev_details['ev_percentage']:+.2f}%")
        print(f"  Breakeven Prob:      {ev_details['breakeven_probability']*100:.1f}%")
        print()
        print("POSITION SIZING ($850 max):")
        print(f"  Max Contracts:       {num_contracts}")
        print(f"  Total Investment:    ${total_investment:.2f}")
        print(f"  Potential Profit:    ${potential_profit:.2f}")
        print(f"  Expected Profit:     ${expected_profit:.2f}")
        print()
        print("LINKS:")
        print(f"  PredictIt:  {signal.predictit_url}")
        print(f"  Polymarket: https://polymarket.com/event/{signal.polymarket_slug}")
        print("=" * 60)

    def _escape_markdown(self, text: str) -> str:
        """Escape special Markdown characters for Telegram."""
        # Telegram Markdown v1 special chars: _ * [ ] ( ) ~ ` > # + - = | { } . !
        # We only escape the most problematic ones for basic formatting
        for char in ['_', '*', '`', '[']:
            text = text.replace(char, '\\' + char)
        return text


# Global notification manager instance
_manager: NotificationManager | None = None


def get_notification_manager() -> NotificationManager:
    """Get the global notification manager instance."""
    global _manager
    if _manager is None:
        _manager = NotificationManager()
    return _manager


def notify_entry(
    contract_name: str,
    action: str,
    predictit_price: float,
    polymarket_price: float,
    spread_pct: float,
    ev_pct: float,
    confidence: str,
    url: str,
) -> None:
    """Convenience function to send entry signal."""
    get_notification_manager().send_entry_signal(
        contract_name, action, predictit_price, polymarket_price,
        spread_pct, ev_pct, confidence, url
    )


def notify_exit(
    contract_name: str,
    reason: str,
    entry_price: float,
    current_price: float,
    pnl_pct: float,
) -> None:
    """Convenience function to send exit signal."""
    get_notification_manager().send_exit_signal(
        contract_name, reason, entry_price, current_price, pnl_pct
    )


def notify_detailed_signal(signal) -> None:
    """Convenience function to send detailed signal report."""
    get_notification_manager().send_detailed_signal_report(signal)


def send_scan_summary(
    scan_number: int,
    matched_pairs: int,
    signals_found: int,
    top_signal: str | None = None,
) -> None:
    """Send a brief scan summary to Telegram."""
    telegram_token = os.environ.get("TELEGRAM_BOT_TOKEN")
    telegram_chat_id = os.environ.get("TELEGRAM_CHAT_ID")

    if not telegram_token or not telegram_chat_id:
        return

    try:
        if signals_found > 0:
            emoji = "🎯" if signals_found > 0 else "📊"
            lines = [
                f"{emoji} *Scan #{scan_number} Complete*",
                "",
                f"📊 Matched Pairs: {matched_pairs}",
                f"⚡ Signals Found: *{signals_found}*",
            ]
            if top_signal:
                lines.append(f"🏆 Top: {top_signal}")
        else:
            # Don't send message if no signals (reduce noise)
            return

        message = "\n".join(lines)

        url = f"https://api.telegram.org/bot{telegram_token}/sendMessage"
        payload = {
            "chat_id": telegram_chat_id,
            "text": message,
            "parse_mode": "Markdown",
        }

        data = urllib.parse.urlencode(payload).encode("utf-8")
        req = urllib.request.Request(url, data=data)
        urllib.request.urlopen(req, timeout=10)

    except Exception as e:
        print(f"Scan summary error: {e}", file=sys.stderr)


if __name__ == "__main__":
    print("Testing Notification System")
    print("=" * 60)

    manager = get_notification_manager()

    # Test entry signal
    print("\n1. Testing ENTRY signal...")
    manager.send_entry_signal(
        contract_name="JD Vance",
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

    # Test exit signal
    print("\n2. Testing EXIT signal...")
    manager.send_exit_signal(
        contract_name="JD Vance",
        reason="Spread narrowed below threshold",
        entry_price=0.35,
        current_price=0.42,
        pnl_pct=15.2,
    )

    time.sleep(2)

    # Test error
    print("\n3. Testing ERROR signal...")
    manager.send_error("API connection timeout after 3 retries")

    print("\n✓ Notification tests complete")
