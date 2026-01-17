# PredictIt-Polymarket Arbitrage Scanner
# Production Docker container for continuous cloud hosting

FROM python:3.11-slim

# Set working directory
WORKDIR /app

# Set environment variables
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1
# Default to hourly scans for cloud hosting
ENV SCAN_INTERVAL=3600
ENV MIN_SPREAD_PCT=20.0
ENV MIN_EV_PCT=5.0

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements first (for better layer caching)
COPY requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy source code
COPY src/ ./src/
COPY main.py .
COPY monitor.py .
COPY health.py .

# Copy data directory (mappings)
COPY data/ ./data/

# Create output directory
RUN mkdir -p /app/output

# Create non-root user for security
RUN useradd --create-home --shell /bin/bash appuser && \
    chown -R appuser:appuser /app
USER appuser

# Expose health check port
EXPOSE 8080

# Health check for cloud platforms
HEALTHCHECK --interval=5m --timeout=30s --start-period=30s --retries=3 \
    CMD curl -f http://localhost:8080/health || exit 1

# Default command: continuous monitoring with hourly scans
CMD ["python", "monitor.py", "--interval", "3600"]
