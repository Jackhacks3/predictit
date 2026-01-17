#!/usr/bin/env python3
"""
Health Check Server

Simple HTTP server that responds to health checks from cloud platforms.
Runs alongside the main monitor process.

Usage:
    python health.py  # Standalone health server on port 8080
"""

import os
import json
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler
from datetime import datetime

# Track monitor status
_status = {
    "healthy": True,
    "last_scan": None,
    "scan_count": 0,
    "signals_found": 0,
    "started_at": datetime.now().isoformat(),
}


def update_status(scan_count: int = None, signals_found: int = None):
    """Update the health status after each scan."""
    global _status
    _status["last_scan"] = datetime.now().isoformat()
    if scan_count is not None:
        _status["scan_count"] = scan_count
    if signals_found is not None:
        _status["signals_found"] = signals_found


class HealthHandler(BaseHTTPRequestHandler):
    """HTTP handler for health check requests."""

    def log_message(self, format, *args):
        """Suppress default logging."""
        pass

    def do_GET(self):
        """Handle GET requests."""
        if self.path == "/health" or self.path == "/":
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()

            response = {
                "status": "healthy" if _status["healthy"] else "unhealthy",
                "timestamp": datetime.now().isoformat(),
                "uptime_since": _status["started_at"],
                "last_scan": _status["last_scan"],
                "scan_count": _status["scan_count"],
                "signals_found": _status["signals_found"],
                "scan_interval": os.environ.get("SCAN_INTERVAL", "3600"),
            }
            self.wfile.write(json.dumps(response, indent=2).encode())

        elif self.path == "/ready":
            # Readiness check - is the app ready to receive traffic?
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"ready": true}')

        else:
            self.send_response(404)
            self.end_headers()


def start_health_server(port: int = 8080):
    """Start the health check server in a background thread."""
    server = HTTPServer(("0.0.0.0", port), HealthHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    print(f"Health check server started on port {port}")
    return server


if __name__ == "__main__":
    # Run standalone for testing
    port = int(os.environ.get("HEALTH_PORT", 8080))
    server = HTTPServer(("0.0.0.0", port), HealthHandler)
    print(f"Health check server running on http://0.0.0.0:{port}")
    print("Endpoints:")
    print("  /health - Health check with status")
    print("  /ready  - Readiness check")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServer stopped.")
