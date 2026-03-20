"""
Example Volatility Model (stub)

Replace this with your own implementation in models/volatility.py

Your volatility module must implement:
    refresh_volatilities() -> None
    get_volatility(symbol: str) -> float  (daily vol as decimal)
"""

# Static fallback volatilities
STATIC_VOLS = {
    "WETH": 0.04, "ETH": 0.04, "WBTC": 0.035, "cbBTC": 0.035,
    "USDC": 0.0005, "USDT": 0.0005, "DAI": 0.0005,
    "wstETH": 0.003, "cbETH": 0.005, "rETH": 0.004,
    "LINK": 0.06, "AAVE": 0.06, "UNI": 0.06,
}

def refresh_volatilities():
    """Refresh volatility data. Stub uses static values."""
    print("  [STUB] Using static volatility estimates")

def get_volatility(symbol):
    """Get daily volatility for a symbol."""
    return STATIC_VOLS.get(symbol, 0.05)
