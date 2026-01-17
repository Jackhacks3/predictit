# Production Optimization Plan

## Current State Assessment

### What's Working
- Real-time API connections to PredictIt and Polymarket
- 14 matched contract pairs
- Telegram notifications sending
- Basic EV calculations

### Critical Issues Found

#### 1. **Maximum EV is only 0.87%** (Target: >5%)
- All mapped contracts are low-probability events (2-8%)
- BUY_NO on these has ~$0.92 cost for ~$0.08 potential profit
- After 12.5% fees, almost no edge remains

#### 2. **Poor Contract Coverage** (14 of 200+ potential)
- Only 2028 nomination markets mapped
- Missing 2026 Senate, House, Governor races
- Missing international elections with better spreads

#### 3. **No Production Safeguards**
- No duplicate signal suppression
- No position tracking
- No historical validation

---

## Optimization Roadmap

### Phase 1: Expand Contract Mappings (HIGH PRIORITY)

**Focus on mid-probability events (30-70%) where spreads create meaningful EV.**

Markets to add:
```
2026 Texas Republican Senate Primary
- Ken Paxton: PI=0.67, PM=0.615 (spread: -8.2%)
- John Cornyn: PI=0.32, PM=0.315 (spread: -1.6%)

2026 Senate Control
- Republican: PI=0.69, PM=0.655 (spread: -5.1%)

2026 Michigan Democratic Senate Primary
- Multiple mid-probability candidates

Brazil 2026 Presidential
- Lula: PM=0.525 (mid-probability, high volume)
```

**Expected Impact:**
- More mid-probability contracts = higher potential EV
- 50-70% probability events with 10% spread = ~3-5% EV

### Phase 2: Signal Quality Improvements

#### A. Minimum Thresholds
```python
# Current (too permissive)
MIN_SPREAD_PCT = 5.0
MIN_EV_PCT = 3.0

# Recommended (production quality)
MIN_SPREAD_PCT = 10.0
MIN_EV_PCT = 5.0
```

#### B. Probability Sweet Spot Filter
Only alert on contracts where:
- Probability is between 25% and 75%
- Both BUY_YES and BUY_NO scenarios are analyzed
- Best EV is selected regardless of direction

#### C. Volume Requirements
- Minimum Polymarket volume: $100,000
- Minimum PredictIt daily volume: Check for liquidity

### Phase 3: Production Safeguards

#### A. Duplicate Signal Suppression
```python
# Track recently alerted signals
# Don't re-alert same opportunity within 4 hours
# Re-alert only if EV improved by >2%
```

#### B. Signal Validation
- Cross-check prices are within expected ranges
- Verify contracts are still active/tradeable
- Check for market manipulation indicators

#### C. Position Tracking
- Track open positions
- Calculate real-time P&L
- Send exit signals when appropriate

---

## Mathematical Reality Check

### Why This Isn't "True Arbitrage"

**True Arbitrage:** Buy on Platform A, simultaneously sell on Platform B, lock in risk-free profit.

**What This System Does:**
- Identifies price discrepancies
- Assumes Polymarket is "correct" probability
- Bets PredictIt will converge to Polymarket price

**Key Risks:**
1. Polymarket could be wrong
2. Prices may not converge before contract expires
3. PredictIt fees are taken regardless of outcome
4. Position limits ($850 max) cap potential profit

### Realistic Profit Expectations

| Scenario | Contracts/Month | Avg EV | Expected Monthly Profit |
|----------|-----------------|--------|------------------------|
| Current System | 2-5 | 0.5% | ~$8-21 |
| Optimized (mid-prob) | 10-20 | 3% | ~$255-510 |
| Best Case | 20-30 | 5% | ~$850-1275 |

**Note:** High variance. Could lose money on any individual trade.

---

## Implementation Priority

### Immediate (Do Now)
1. Add Texas Senate Primary mappings
2. Add 2026 Senate Control mapping
3. Increase MIN_EV_PCT to 3.0
4. Add probability range filter (25-75%)

### Short-term (This Week)
1. Implement duplicate signal suppression
2. Add signal validation checks
3. Expand to 30+ contract mappings

### Medium-term (This Month)
1. Historical backtesting
2. Position tracking with P&L
3. Automated mapping discovery

---

## Honest Assessment

**Is this system production-ready for high returns?**

**NO** - In its current state:
- Maximum EV found: 0.87%
- All opportunities are marginal
- No high-confidence, high-return signals exist

**Can it become production-ready?**

**MAYBE** - With optimizations:
- Need to find contracts with >5% EV
- Requires expanded mapping coverage
- Mid-probability events are key
- Even then, expect modest returns with high variance

**Bottom Line:**
This is a **price discrepancy detector**, not a money printer.
Treat it as a research tool, not a trading system, until:
1. Consistent >5% EV opportunities are found
2. Historical backtesting validates the signals
3. Position tracking confirms real-world profitability
