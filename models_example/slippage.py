"""
Example Slippage Model (stub)

Replace this with your own implementation in models/slippage.py

Your slippage module must implement:
    refresh_slippage_cache() -> None
    get_slippage(collateral_symbol: str, size_usd: float) -> float
"""

SLIPPAGE_TIERS = [
    (1_000_000, 0.001),
    (10_000_000, 0.005),
    (50_000_000, 0.015),
    (200_000_000, 0.030),
    (float("inf"), 0.050),
]

def refresh_slippage_cache():
    """Refresh slippage data. Stub uses static tiers."""
    print("  [STUB] Using static slippage tiers")

def get_slippage(collateral_symbol, size_usd):
    """Estimate slippage for a liquidation of given size."""
    for threshold, slip in SLIPPAGE_TIERS:
        if size_usd <= threshold:
            return slip
    return 0.05
